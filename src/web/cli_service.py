"""
CLI Service for communicating with the fabric fusion CLI interface.

This service provides fabric fusion functionality by calling the command-line interface
directly via subprocess calls.

SEGMIND API INTEGRATION:
=======================

This service integrates with Segmind's AI Fabric Pattern Changer API to merge model 
images with fabric swatch patterns. The API has been updated to match the official 
Segmind documentation:

API Endpoint: https://api.segmind.com/workflows/678c9d596426baad7e539397-v4

API Request Format:
- model_image: URL to model image (person wearing plain clothing)
- fabric_image: URL to fabric swatch/pattern image  
- select_dress: Garment type description (e.g., "shirt", "polo shirt", "t-shirt")

IMAGE URL HANDLING:
==================

The API expects image URLs rather than base64 data URLs. This service supports two modes:

1. WEB APP MODE (Recommended):
   - When base_url is provided, images are served as web URLs
   - Format: http://localhost:5000/uploads/filename.jpg
   - More efficient than base64 encoding
   - Requires web app to be running

2. FALLBACK MODE:
   - When base_url is not provided, images are converted to base64 data URLs
   - Format: data:image/jpeg;base64,<encoded_data>
   - Works independently of web app
   - Less efficient but more compatible

The system automatically chooses the best approach based on whether base_url is provided.
"""

import json
import subprocess
import sys
import os
import asyncio
import logging
from typing import Dict, Any, Optional
from pathlib import Path

from src.config_apply import CONFIG


class CLIService:
    """
    Service for communicating with the CLI interface.
    
    This service provides a bridge between the web application and the command-line
    interface for fabric fusion operations. It handles the execution of CLI commands
    and manages communication with the Segmind AI Fabric Pattern Changer API.
    
    KEY FEATURES:
    - Executes CLI commands asynchronously via subprocess
    - Supports both web URLs and base64 data URLs for image handling
    - Provides comprehensive error reporting and logging
    - Integrates with Segmind API for AI-powered image generation
    
    The service automatically chooses the optimal image URL strategy based on whether
    a base_url is provided, ensuring compatibility with both web app and standalone usage.
    """
    
    def __init__(self):
        """Initialize the CLI service."""
        self.config = CONFIG
        self.cli_script = Path(__file__).parent.parent.parent / 'generate_image.py'
        self.logger = logging.getLogger(__name__)

    def _build_cli_env(self) -> dict:
        """Build env dict for CLI subprocess so it sees same API keys and paths as the web app."""
        env = dict(os.environ)
        if not self.config:
            return env
        # Overlay CONFIG values so subprocess gets them even when CONFIG was loaded from a missing .env path
        for key in (
            "GEMINI_API_KEY", "SEGMIND_API_KEY", "LOG_DIR",
            "GEMINI_IMAGE_MODEL", "GEMINI_CONTENT_MODEL",
            "SEGMIND_API_URL", "IMAGE_PROVIDER",
        ):
            try:
                val = getattr(self.config, key, None)
                if val is None and hasattr(self.config, "__getitem__"):
                    try:
                        val = self.config[key]
                    except (KeyError, TypeError):
                        val = None
                if val is not None and str(val).strip():
                    env[key] = str(val).strip()
            except (TypeError, KeyError, AttributeError):
                pass
        return env
    
    def get_ngrok_url(self) -> Optional[str]:
        """
        Get the ngrok public URL if available.
        
        Returns:
            The ngrok public URL if running and properly configured, None otherwise.
        """
        try:
            import requests
            response = requests.get('http://localhost:4040/api/tunnels', timeout=2)
            if response.status_code == 200:
                data = response.json()
                tunnels = data.get('tunnels', [])
                
                # Check if any tunnel is forwarding to our app's port
                app_port = self.config.PORT
                for tunnel in tunnels:
                    addr = tunnel.get('config', {}).get('addr', '')
                    if f':{app_port}' in addr:
                        return tunnel.get('public_url')
            
            return None
        except:
            return None
    
    def _get_image_url(self, image_path: str, base_url: str = None) -> str:
        """
        Convert local image file to URL for API upload.
        
        Args:
            image_path: Path to local image file
            base_url: Base URL for the web app (e.g., "http://localhost:5000")
            
        Returns:
            URL for the image (either web app URL or base64 data URL as fallback)
        """
        # If we have a base URL, try to create a web app URL
        if base_url:
            # Extract filename from path
            filename = os.path.basename(image_path)
            # Create URL that would be served by the web app
            web_url = f"{base_url}/uploads/{filename}"
            return web_url
        
        # Fallback to base64 data URL (for when web app is not available)
        # This would require the same logic as in ImageProcessor
        # For now, we'll use a simple approach
        return f"data:image/jpeg;base64,{self._encode_image_to_base64(image_path)}"
    
    def _encode_image_to_base64(self, image_path: str) -> str:
        """
        Encode an image file to base64 string.
        
        Args:
            image_path: Path to the image file
            
        Returns:
            Base64 encoded string of the image
        """
        try:
            import base64
            with open(image_path, 'rb') as image_file:
                encoded_string = base64.b64encode(image_file.read()).decode()
                return encoded_string
        except Exception as e:
            self.logger.error(f"Failed to encode image {image_path}: {str(e)}")
            raise
        
    async def _run_cli_command(self, command: list, timeout: int = None) -> Dict[str, Any]:
        """
        Run a CLI command and return the result.
        
        Args:
            command: List of command arguments
            timeout: Timeout in seconds
            
        Returns:
            The result from the CLI command
        """
        if timeout is None:
            timeout = self.config.CLI_TIMEOUT
            
        try:
            # Log the command being executed for debugging
            self.logger.info(f"Executing CLI command: {' '.join(command)}")
            # Pass through env so CLI subprocess sees same API keys and config as web app (fixes Docker/Dokploy path vs env)
            subprocess_env = self._build_cli_env()
            # Run the command
            result = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(self.cli_script.parent),
                env=subprocess_env
            )
            
            stdout, stderr = await asyncio.wait_for(
                result.communicate(), 
                timeout=timeout
            )
            
            stdout_text = stdout.decode('utf-8').strip()
            stderr_text = stderr.decode('utf-8').strip()
            
            # Log both stdout and stderr for debugging
            if stdout_text:
                self.logger.debug(f"CLI stdout: {stdout_text}")
            if stderr_text:
                self.logger.warning(f"CLI stderr: {stderr_text}")
            
            if result.returncode != 0:
                # Enhanced error reporting with full context
                error_details = {
                    "return_code": result.returncode,
                    "stderr": stderr_text,
                    "stdout": stdout_text,
                    "command": ' '.join(command)
                }
                
                # Try to parse stderr as JSON for structured error info
                try:
                    if stderr_text.startswith('{') and stderr_text.endswith('}'):
                        stderr_json = json.loads(stderr_text)
                        error_details["structured_error"] = stderr_json
                except json.JSONDecodeError:
                    pass
                
                self.logger.error(f"CLI command failed: {error_details}")
                return {"error": f"CLI command failed: {stderr_text}", "details": error_details}
            
            # Try to parse as JSON first
            try:
                return json.loads(stdout_text)
            except json.JSONDecodeError:
                # Return as text result if not JSON
                return {"result": stdout_text}
                
        except asyncio.TimeoutError:
            error_msg = f"CLI command timed out after {timeout} seconds"
            self.logger.error(error_msg)
            return {"error": error_msg}
        except Exception as e:
            error_msg = f"CLI command failed: {str(e)}"
            self.logger.error(error_msg, exc_info=True)
            return {"error": error_msg}
    
    async def merge_swatch_batch(self, model_image: str, swatch_image: str, 
                                instructions: str, quantity: int, output_path: str,
                                batch_id: str = None, base_url: str = None, 
                                timeout_minutes: int = 4, cad_design: str = None) -> Dict[str, Any]:
        """
        Process a batch of fabric fusion operations via CLI using Segmind API.
        
        This method calls the Segmind AI Fabric Pattern Changer API to merge model images
        with fabric swatch patterns. The API has been updated to match the official 
        Segmind documentation and now supports both web URLs and base64 data URLs.
        
        API INTEGRATION DETAILS:
        - Endpoint: https://api.segmind.com/workflows/688ec2dfb21edd4d1857d85a-v1
        - Authentication: Uses SEGMIND_API_KEY environment variable
        - Request format: JSON with model_image, fabric_image, and select_dress fields
        
        IMAGE URL STRATEGY:
        - When base_url is provided: Images are served as web URLs (e.g., 
          http://localhost:5000/uploads/filename.jpg)
        - When base_url is None: Images are converted to base64 data URLs for 
          compatibility when web app is not available
        
        Args:
            model_image: Path to the model image file (person wearing plain clothing)
            swatch_image: Path to the fabric swatch image file (pattern to apply)
            instructions: Specific instructions for the merge process (used to extract garment type)
            quantity: Number of images to generate (1-50)
            output_path: Base path for output files (will be numbered)
            batch_id: Optional batch ID for tracking and logging
            base_url: Base URL for web app (e.g., "http://localhost:5000"). When provided,
                     images are served as web URLs instead of base64 data URLs.
            timeout_minutes: Maximum time to wait for each image generation in minutes (default: 4)
            
        Returns:
            Dictionary containing batch results and metadata including:
            - batch_id: Unique identifier for the batch
            - results: List of individual image processing results
            - success/failure counts
            - processing times and error messages
            
        Example:
            # With web app running (recommended)
            result = await cli_service.merge_swatch_batch(
                model_image="uploads/model.jpg",
                swatch_image="uploads/pattern.jpg", 
                instructions="Apply pattern to polo shirt",
                quantity=3,
                output_path="output/result_001.jpg",
                base_url="http://localhost:5000"
            )
            
            # Without web app (fallback mode)
            result = await cli_service.merge_swatch_batch(
                model_image="uploads/model.jpg",
                swatch_image="uploads/pattern.jpg",
                instructions="Apply pattern to shirt", 
                quantity=1,
                output_path="output/result_001.jpg"
                # base_url=None (default)
            )
        """
        # Determine the appropriate URLs for the images
        model_url = self._get_image_url(model_image, base_url)
        swatch_url = self._get_image_url(swatch_image, base_url)
        
        command = [
            sys.executable, str(self.cli_script),
            '--json',  # Request JSON output for programmatic parsing
            '--log-dir', self.config["LOG_DIR"],
            'merge',
            model_url,  # Pass URL directly instead of file path
            swatch_url,  # Pass URL directly instead of file path
            output_path,
            '--instructions', instructions,
            '--quantity', str(quantity),
            '--timeout-minutes', str(timeout_minutes)
        ]

        if cad_design:
            cad_url = self._get_image_url(cad_design, base_url)
            command.extend(['--cad-design', cad_url])
        
        if batch_id:
            command.extend(['--batch-id', batch_id])
        
        return await self._run_cli_command(command)
    
    async def predict_processing_time(self, quantity: int) -> Dict[str, Any]:
        """
        Predict processing time for a batch of images.
        
        Args:
            quantity: Number of images to be processed
            
        Returns:
            Dictionary with predicted processing time
        """
        command = [
            sys.executable, str(self.cli_script),
            '--json',
            '--log-dir', self.config["LOG_DIR"],
            'predict-time',
            '--quantity', str(quantity)
        ]
        
        return await self._run_cli_command(command)
    
    async def list_logs(self, begin_date: str, end_date: str) -> Dict[str, Any]:
        """
        List processing logs within a date range.
        
        Args:
            begin_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            
        Returns:
            Dictionary with log entries
        """
        command = [
            sys.executable, str(self.cli_script),
            '--json',
            '--log-dir', self.config["LOG_DIR"],
            'list-logs',
            '--begin-date', begin_date,
            '--end-date', end_date
        ]
        
        return await self._run_cli_command(command)