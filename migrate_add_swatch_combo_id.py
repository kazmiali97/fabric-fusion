#!/usr/bin/env python3
"""
Migration script to add swatch_combo_id to existing batch images.

This script backfills the swatch_combo_id field for images in existing batches
that were processed before the combo filtering feature was added.

Usage:
    python migrate_add_swatch_combo_id.py
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from src.web.dashboard_storage import DashboardJobStorage
from src.config_apply import CONFIG
import json
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def migrate_batch_images():
    """Migrate existing batch images to include swatch_combo_id."""
    db_path = str(Path(CONFIG["LOG_DIR"]) / 'dashboard_jobs.sqlite')
    storage = DashboardJobStorage(db_path=db_path)
    
    # Get all batches with matrix_combinations
    all_jobs = storage.get_all_jobs()
    matrix_batches = [job for job in all_jobs if job.get('matrix_combinations')]
    
    logger.info(f"Found {len(matrix_batches)} batches with matrix combinations")
    
    updated_count = 0
    total_images_updated = 0
    
    for job in matrix_batches:
        batch_id = job['id']
        matrix_combinations = job.get('matrix_combinations', [])
        generated_images = job.get('generated_images', [])
        
        if not generated_images or not matrix_combinations:
            continue
        
        # Check if any images are missing swatch_combo_id
        needs_update = False
        updated_images = []
        
        for img in generated_images:
            # If image already has swatch_combo_id, keep it
            if img.get('swatch_combo_id'):
                updated_images.append(img)
                continue
            
            needs_update = True
            
            # Try to find the combo using combination_info
            combo_id = None
            combination_info = img.get('combination_info', {})
            
            if combination_info:
                # Method 1: Use swatch_combo_id from combination_info if present
                combo_id = combination_info.get('swatch_combo_id')
                
                # Method 2: Match by swatch_name
                if not combo_id:
                    swatch_name = combination_info.get('swatch_name')
                    if swatch_name:
                        for combo in matrix_combinations:
                            if combo.get('swatch_combo', {}).get('name') == swatch_name:
                                combo_id = combo.get('swatch_combo', {}).get('id')
                                break
                
                # Method 3: Match by combination_index
                if not combo_id:
                    combination_index = combination_info.get('combination_index')
                    if combination_index and combination_index > 0:
                        # combination_index is 1-based, convert to 0-based
                        combo_idx = combination_index - 1
                        if combo_idx < len(matrix_combinations):
                            combo_id = matrix_combinations[combo_idx].get('swatch_combo', {}).get('id')
            
            # If we found a combo_id, add it to the image
            if combo_id:
                img['swatch_combo_id'] = combo_id
                # Also ensure combination_info has it
                if 'combination_info' not in img:
                    img['combination_info'] = {}
                img['combination_info']['swatch_combo_id'] = combo_id
                logger.info(f"  Image {img.get('id', 'unknown')}: Added swatch_combo_id={combo_id}")
            else:
                logger.warning(f"  Image {img.get('id', 'unknown')}: Could not determine swatch_combo_id")
            
            updated_images.append(img)
        
        # Update the batch if we made changes
        if needs_update:
            try:
                storage.update_job(batch_id, generated_images=updated_images)
                updated_count += 1
                total_images_updated += len([img for img in updated_images if img.get('swatch_combo_id')])
                logger.info(f"✓ Updated batch {batch_id}: {len(updated_images)} images")
            except Exception as e:
                logger.error(f"✗ Failed to update batch {batch_id}: {e}")
    
    logger.info(f"\nMigration complete!")
    logger.info(f"  Batches updated: {updated_count}/{len(matrix_batches)}")
    logger.info(f"  Total images updated: {total_images_updated}")


if __name__ == '__main__':
    try:
        migrate_batch_images()
    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=True)
        sys.exit(1)

