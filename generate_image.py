#!/usr/bin/env python3
"""
Command-line interface for fabric fusion operations.

This script provides a complete CLI interface for all fabric fusion functionality,
including image generation, log retrieval, and processing time prediction.

Usage:
    # Generate images
    python generate_image.py merge model.jpg swatch.jpg output.jpg --quantity 3
    
    # List logs
    python generate_image.py list-logs --begin-date 2024-01-01 --end-date 2024-12-31
    
    # Predict processing time
    python generate_image.py predict-time --quantity 5
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path

# Add the src directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.core.image_processing import ImageProcessor
from src.core.database import SwatchLogger
from src.config_apply import CONFIG

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def merge_images(args):
    """Generate images using the core functionality."""
    
    # Set up logging
    log_dir = args.log_dir or os.getenv('LOG_DIR', '/tmp')
    os.environ['LOG_DIR'] = log_dir
    db_logger = SwatchLogger()
    
    try:
        # Determine model and swatch URLs/Paths
        model_input = args.model_url or args.model_image
        swatch_input = args.swatch_url or args.swatch_image
        
        # Validate inputs - check if they're URLs or local files
        def is_url(input_str):
            return input_str.startswith(('http://', 'https://', 'data:'))
        
        model_is_url = is_url(model_input)
        swatch_is_url = is_url(swatch_input)
        
        # For local files, validate they exist
        if not model_is_url:
            model_path = Path(model_input)
            if not model_path.exists():
                error_msg = f"Model image not found: {model_path}"
                logger.error(error_msg)
                if args.json:
                    print(json.dumps({"success": False, "error": error_msg, "type": "file_not_found"}))
                else:
                    print(f"Error: {error_msg}")
                return False
        
        if not swatch_is_url:
            swatch_path = Path(swatch_input)
            if not swatch_path.exists():
                error_msg = f"Swatch image not found: {swatch_path}"
                logger.error(error_msg)
                if args.json:
                    print(json.dumps({"success": False, "error": error_msg, "type": "file_not_found"}))
                else:
                    print(f"Error: {error_msg}")
                return False
        
        # Create output directory if needed
        output_path = Path(args.output_path)
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            error_msg = f"Failed to create output directory {output_path.parent}: {str(e)}"
            logger.error(error_msg)
            if args.json:
                print(json.dumps({"success": False, "error": error_msg, "type": "directory_error"}))
            else:
                print(f"Error: {error_msg}")
            return False
        
        # Initialize processor
        processor = ImageProcessor()
        
        # Handle CAD design
        cad_design = args.cad_design
        cad_is_url = is_url(cad_design) if cad_design else False

        # Process the batch with explicit URLs
        batch_result = await processor.merge_swatch_batch(
            model_image=model_input,
            swatch_image=swatch_input,
            instructions=args.instructions,
            quantity=args.quantity,
            output_path=str(output_path),
            log_message=args.log_message,
            batch_id=args.batch_id,
            model_is_url=model_is_url,
            swatch_is_url=swatch_is_url,
            timeout_minutes=args.timeout_minutes,
            cad_design=cad_design,
            cad_is_url=cad_is_url
        )
        
        # Log results to database
        for result in batch_result["results"]:
            log_row = {
                "batch_id": batch_result["batch_id"],
                "model_image": batch_result["model_image"],
                "swatch_image": batch_result["swatch_image"],
                "cad_design": batch_result.get("cad_design", {}).get("url") if "cad_design" in batch_result else None,
                "output_file": result["output_file"],
                "exec_datetime": batch_result["batch_start_time"],
                "succeeded": int(result["succeeded"]),
                "error_message": result["error_message"],
                "log_message": batch_result["log_message"],
                "batch_start_time": batch_result["batch_start_time"],
                "duration_seconds": result["duration_seconds"],
                "critique_score": result.get("critique_score")
            }
            db_logger.log_image_attempt(log_row)
        
        # Output results in JSON format for programmatic consumption
        if args.json:
            print(json.dumps({
                "success": True,
                "batch_id": batch_result["batch_id"],
                "total_images": len(batch_result["results"]),
                "successful": sum(1 for r in batch_result["results"] if r["succeeded"]),
                "failed": sum(1 for r in batch_result["results"] if not r["succeeded"]),
                "results": batch_result["results"]
            }))
        else:
            # Human-readable output
            print(f"Batch {batch_result['batch_id']} completed!")
            print(f"Generated {len(batch_result['results'])} images")
            print(f"Successful: {sum(1 for r in batch_result['results'] if r['succeeded'])}")
            print(f"Failed: {sum(1 for r in batch_result['results'] if not r['succeeded'])}")
            
            for result in batch_result['results']:
                status = "✓" if result['succeeded'] else "✗"
                print(f"{status} {result['output_file']}")
                if not result['succeeded'] and result.get('error_message'):
                    print(f"  Error: {result['error_message']}")
        
        return True
            
    except Exception as e:
        error_msg = str(e)
        error_type = type(e).__name__
        stack_trace = traceback.format_exc()
        
        logger.error(f"Error in merge_images: {error_msg}")
        logger.error(f"Stack trace: {stack_trace}")
        
        if args.json:
            error_response = {
                "success": False, 
                "error": error_msg,
                "type": error_type,
                "stack_trace": stack_trace
            }
            print(json.dumps(error_response))
        else:
            print(f"Error: {error_msg}")
            if args.verbose:
                print(f"Stack trace:\n{stack_trace}")
        return False
    finally:
        db_logger.close()


def list_logs(args):
    """List processing logs between specified dates."""
    
    # Set up logging
    log_dir = args.log_dir or os.getenv('LOG_DIR', '/tmp')
    os.environ['LOG_DIR'] = log_dir
    db_logger = SwatchLogger()
    
    try:
        logs = db_logger.fetch_logs(args.begin_date, args.end_date)
        
        if args.json:
            print(json.dumps({
                "success": True,
                "count": len(logs),
                "begin_date": args.begin_date,
                "end_date": args.end_date,
                "logs": logs
            }))
        else:
            # Human-readable output
            result_text = f"Found {len(logs)} log entries between {args.begin_date} and {args.end_date}\n\n"
            
            for log in logs:
                result_text += f"Batch: {log['batch_id']}\n"
                result_text += f"Model: {log['model_image']}\n"
                result_text += f"Swatch: {log['swatch_image']}\n"
                if log.get('cad_design'):
                    result_text += f"CAD Design: {log['cad_design']}\n"
                result_text += f"Output: {log['output_file']}\n"
                result_text += f"Success: {'Yes' if log['succeeded'] else 'No'}\n"
                if log['error_message']:
                    result_text += f"Error: {log['error_message']}\n"
                result_text += f"Date: {log['exec_datetime']}\n"
                result_text += "-" * 50 + "\n"
            
            print(result_text)
        
        return True
        
    except Exception as e:
        error_msg = str(e)
        error_type = type(e).__name__
        stack_trace = traceback.format_exc()
        
        logger.error(f"Error fetching logs: {error_msg}")
        logger.error(f"Stack trace: {stack_trace}")
        
        if args.json:
            error_response = {
                "success": False, 
                "error": error_msg,
                "type": error_type,
                "stack_trace": stack_trace
            }
            print(json.dumps(error_response))
        else:
            print(f"Error fetching logs: {error_msg}")
            if args.verbose:
                print(f"Stack trace:\n{stack_trace}")
        return False
    finally:
        db_logger.close()


def predict_time(args):
    """Predict processing time for a batch of images."""
    
    # Set up logging
    log_dir = args.log_dir or os.getenv('LOG_DIR', '/tmp')
    os.environ['LOG_DIR'] = log_dir
    db_logger = SwatchLogger()
    
    try:
        # Get recent timings for prediction
        timings = db_logger.fetch_recent_timings(min(100, args.quantity * 10))
        
        # Use ImageProcessor's prediction logic
        processor = ImageProcessor()
        predicted_seconds = processor.predict_processing_time(args.quantity, timings)
        
        if args.json:
            print(json.dumps({
                "success": True,
                "predicted_seconds": predicted_seconds,
                "quantity": args.quantity
            }))
        else:
            print(f"Predicted processing time: {predicted_seconds} seconds for {args.quantity} images")
        
        return True
        
    except Exception as e:
        error_msg = str(e)
        error_type = type(e).__name__
        stack_trace = traceback.format_exc()
        
        logger.error(f"Error predicting time: {error_msg}")
        logger.error(f"Stack trace: {stack_trace}")
        
        if args.json:
            error_response = {
                "success": False, 
                "error": error_msg,
                "type": error_type,
                "stack_trace": stack_trace
            }
            print(json.dumps(error_response))
        else:
            print(f"Error predicting time: {error_msg}")
            if args.verbose:
                print(f"Stack trace:\n{stack_trace}")
        return False
    finally:
        db_logger.close()


def main():
    """Main entry point with subcommand support."""
    parser = argparse.ArgumentParser(
        description='Command-line interface for fabric fusion operations',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Generate 3 images
    python generate_image.py merge model.jpg swatch.jpg output.jpg --quantity 3
    
    # List recent logs
    python generate_image.py list-logs --begin-date 2024-01-01 --end-date 2024-12-31
    
    # Predict processing time
    python generate_image.py predict-time --quantity 5
        """
    )
    
    # Global options
    parser.add_argument('--log-dir', help='Log directory (default: $LOG_DIR or /tmp)')
    parser.add_argument('--json', action='store_true', help='Output results in JSON format')
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose logging')
    
    # Subcommands
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Merge command
    merge_parser = subparsers.add_parser('merge', help='Generate merged images')
    merge_parser.add_argument('model_image', help='URL or path to model image')
    merge_parser.add_argument('swatch_image', help='URL or path to swatch image')
    merge_parser.add_argument('output_path', help='Output path (will be numbered)')
    merge_parser.add_argument('--instructions', default='Merge swatch onto model', 
                             help='Processing instructions')
    merge_parser.add_argument('--quantity', type=int, default=1, 
                             help='Number of images to generate')
    merge_parser.add_argument('--log-message', help='Optional log message')
    merge_parser.add_argument('--batch-id', help='Optional batch ID')
    merge_parser.add_argument('--model-url', help='URL to model image (alternative to model_image path)')
    merge_parser.add_argument('--swatch-url', help='URL to swatch image (alternative to swatch_image path)')
    merge_parser.add_argument('--timeout-minutes', type=int, default=4,
                             help='Maximum time to wait for each image generation in minutes (default: 4)')
    merge_parser.add_argument('--cad-design', help='URL or path to CAD design file')
    
    # List logs command
    logs_parser = subparsers.add_parser('list-logs', help='List processing logs')
    logs_parser.add_argument('--begin-date', required=True, 
                            help='Start date (YYYY-MM-DD)')
    logs_parser.add_argument('--end-date', required=True, 
                            help='End date (YYYY-MM-DD)')
    
    # Predict time command
    predict_parser = subparsers.add_parser('predict-time', help='Predict processing time')
    predict_parser.add_argument('--quantity', type=int, required=True,
                               help='Number of images to predict for')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Handle no subcommand (backward compatibility)
    if not args.command:
        parser.print_help()
        return 1
    
    # Execute the appropriate command
    try:
        if args.command == 'merge':
            success = asyncio.run(merge_images(args))
        elif args.command == 'list-logs':
            success = list_logs(args)
        elif args.command == 'predict-time':
            success = predict_time(args)
        else:
            parser.print_help()
            return 1
        
        return 0 if success else 1
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
        return 1
    except Exception as e:
        error_msg = f"Unexpected error: {str(e)}"
        logger.error(error_msg, exc_info=True)
        if args.json:
            print(json.dumps({"success": False, "error": error_msg, "type": "unexpected_error"}))
        else:
            print(f"Error: {error_msg}")
        return 1


if __name__ == "__main__":
    sys.exit(main())