"""
Batch job management for the web application.
"""

import uuid
import json
import threading
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path
from .dashboard_storage import DashboardJobStorage
from src.config_apply import CONFIG

class BatchManager:
    """Manages batch jobs and their processing status."""
    
    def __init__(self, logger, cli_service, dashboard_storage: DashboardJobStorage, queue_manager=None):
        """Initialize the batch manager."""
        self.logger = logger
        self.cli_service = cli_service
        self.dashboard_storage = dashboard_storage
        self.processing_threads = {}  # Track processing threads
        self.web_logger = logging.getLogger(__name__)
        self.queue_manager = queue_manager
        
    def _validate_image_dimensions(self, image_path: str, max_width: int, max_height: int, image_type: str):
        """Validate image dimensions for a given image type."""
        from src.core.image_processing import ImageProcessor
        image_processor = ImageProcessor()
        image_processor.validate_image_dimensions(image_path, max_width, max_height, image_type)
    
    def _create_image_data(self, filename: str, full_path: str) -> Dict[str, str]:
        """Create image data dictionary for storage."""
        return {
            'name': filename,
            'path': full_path,
            'url': f'/uploads/{filename}'
        }
    
    def create_batch(self, name: str, model_image: str, swatch_image: str, 
                    instructions: str, quantity: int, user_email: str, timeout_minutes: int = 4) -> str:
        """Create a new batch job."""
        batch_id = str(uuid.uuid4())
        
        model_path = str(Path(CONFIG["UPLOAD_FOLDER"]) / model_image)
        swatch_path = str(Path(CONFIG["UPLOAD_FOLDER"]) / swatch_image)
        
        self._validate_image_dimensions(model_path, CONFIG.MODEL_MAX_WIDTH_PIXELS, CONFIG.MODEL_MAX_HEIGHT_PIXELS, "model")
        self._validate_image_dimensions(swatch_path, CONFIG.SWATCH_MAX_WIDTH_PIXELS, CONFIG.SWATCH_MAX_HEIGHT_PIXELS, "swatch")
        
        model_image_data = self._create_image_data(model_image, model_path)
        swatch_image_data = self._create_image_data(swatch_image, swatch_path)
        cad_design_data = {
            'name': 'No CAD Design',
            'path': '',
            'url': ''
        }
        
        self.dashboard_storage.create_job(
            batch_id=batch_id, name=name, model_image=model_image_data,
            swatch_image=swatch_image_data, cad_design=cad_design_data,
            instructions=instructions, quantity=quantity, user_email=user_email, 
            timeout_minutes=timeout_minutes
        )
        
        self.web_logger.info(f"Created batch {batch_id} for user {user_email} with {quantity} images")
        return batch_id
    
    def queue_for_processing(self, batch_id: str) -> int:
        """Add a batch job to the processing queue."""
        if not getattr(CONFIG, 'ENABLE_QUEUE_MODE', True):
            return self.start_processing_immediate(batch_id)
        
        if not self.queue_manager:
            self.web_logger.error(f"Queue manager not initialized, falling back to immediate processing")
            return self.start_processing_immediate(batch_id)
        
        position = self.queue_manager.add_to_queue(batch_id)
        if position > 0:
            self.web_logger.info(f"Added batch {batch_id} to queue at position {position}")
        else:
            self.web_logger.error(f"Failed to add batch {batch_id} to queue")
        
        return position
    
    def start_processing_immediate(self, batch_id: str) -> int:
        """Start processing a batch job immediately (legacy behavior)."""
        return 1 if self.start_processing(batch_id) else -1
    
    def start_processing(self, batch_id: str):
        """Start processing a batch job asynchronously."""
        job = self.dashboard_storage.get_job(batch_id)
        if not job:
            self.web_logger.error(f"Attempted to start processing for non-existent batch {batch_id}")
            return False
        
        self.dashboard_storage.update_job(batch_id, status='running', progress=0)
        self.web_logger.info(f"Started processing batch {batch_id}")
        
        thread = threading.Thread(target=self._process_batch_sync, args=(batch_id,))
        thread.daemon = True
        thread.start()
        self.processing_threads[batch_id] = thread
        
        return True
    
    def _process_batch_sync(self, batch_id: str):
        """Synchronous wrapper for async processing."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._process_batch(batch_id))
        except Exception as e:
            self.web_logger.error(f"Error in batch processing thread for {batch_id}: {str(e)}", exc_info=True)
        finally:
            loop.close()
    
    def _get_base_url(self, batch_id: str) -> str:
        """Determine the base URL for processing."""
        if CONFIG.BASE_URL:
            base_url = CONFIG.BASE_URL
            self.web_logger.info(f"Using configured BASE_URL for batch {batch_id}: {base_url}")
        elif CONFIG.FLASK_ENV == 'development':
            base_url = self._get_development_url(batch_id)
        else:
            base_url = self._get_fallback_url(batch_id)
        
        return base_url
    
    def _get_development_url(self, batch_id: str) -> str:
        """Get development URL (ngrok or local)."""
        ngrok_url = self.cli_service.get_ngrok_url()
        if ngrok_url:
            base_url = ngrok_url
            self.web_logger.info(f"Using ngrok URL for batch {batch_id}: {base_url}")
        else:
            base_url = f"http://{CONFIG.HOST}:{CONFIG.PORT}" if CONFIG.HOST != '0.0.0.0' else f"http://localhost:{CONFIG.PORT}"
            self.web_logger.info(f"Using local URL for batch {batch_id}: {base_url}")
        return base_url
    
    def _get_fallback_url(self, batch_id: str) -> str:
        """Get fallback URL for production."""
        base_url = f"http://{CONFIG.HOST}:{CONFIG.PORT}" if CONFIG.HOST != '0.0.0.0' else f"http://localhost:{CONFIG.PORT}"
        self.web_logger.warning(f"BASE_URL not configured in production, using local URL for batch {batch_id}: {base_url}")
        return base_url
    
    def _handle_processing_error(self, batch_id: str, result: Dict[str, Any]):
        """Handle processing errors and update job status."""
        error_message = result['error']
        error_details = result.get('details', {})
        
        self.web_logger.error(f"Batch {batch_id} failed: {error_message}")
        if error_details:
            self.web_logger.error(f"Error details for batch {batch_id}: {json.dumps(error_details, indent=2)}")
        
        enhanced_error = error_message
        if error_details:
            enhanced_error += f"\n\nDetails:\n{json.dumps(error_details, indent=2)}"
        
        self.dashboard_storage.update_job(batch_id, status='failed', error_message=enhanced_error, progress=0)
    
    def _create_image_entry(self, batch_id: str, img_result: Dict[str, Any], output_path: str, index: int, swatch_combo_id: int = None, combination_index: int = None) -> Dict[str, Any]:
        """Create an image entry for successful results."""
        output_file = img_result.get('output_file', f"{output_path.replace('001', f'{index+1:03}')}")
        
        # Generate unique ID - include combination_index for matrix batches to avoid duplicates
        if combination_index is not None:
            # For matrix batches: img_{batch_id}_combo{combination_index}_img{index}
            image_id = f"img_{batch_id}_combo{combination_index}_img{index}"
        else:
            # For regular batches: img_{batch_id}_{index}
            image_id = f"img_{batch_id}_{index}"
        
        image_entry = {
            'id': image_id,
            'url': f'/output/{Path(output_file).name}',
            'path': output_file,
            'is_favorite': False,
            'quality_check': False,
            'critique_score': img_result.get('critique_score')
        }
        
        # Add swatch_combo_id if provided (for matrix batches)
        if swatch_combo_id is not None:
            image_entry['swatch_combo_id'] = swatch_combo_id
        
        if hasattr(self, '_temp_existing_images') and self._temp_existing_images:
            image_entry['generated_at'] = datetime.now().isoformat()
            # For additional images, also include combination_index if available
            if combination_index is not None:
                image_entry['id'] = f"img_{batch_id}_combo{combination_index}_additional_{index}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            else:
                image_entry['id'] = f"img_{batch_id}_additional_{index}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        return image_entry
    
    def _process_successful_results(self, batch_id: str, result: Dict[str, Any], output_path: str, swatch_combo_id: int = None, combination_index: int = None) -> List[Dict[str, Any]]:
        """Process successful results and return generated images."""
        generated_images = []
        successful_count = 0
        failed_count = 0
        
        for i, img_result in enumerate(result['results']):
            if img_result.get('succeeded', False):
                image_entry = self._create_image_entry(
                    batch_id, img_result, output_path, i, 
                    swatch_combo_id=swatch_combo_id,
                    combination_index=combination_index
                )
                generated_images.append(image_entry)
                successful_count += 1
            else:
                failed_count += 1
                error_msg = img_result.get('error_message', 'Unknown error')
                self.web_logger.warning(f"Image {i+1} in batch {batch_id} failed: {error_msg}")
        
        self.web_logger.info(f"Batch {batch_id} completed: {successful_count} successful, {failed_count} failed")
        return generated_images
    
    def _update_job_with_results(self, batch_id: str, generated_images: List[Dict[str, Any]]):
        """Update job with final results."""
        # Ensure generated_images is a list
        if generated_images is None:
            generated_images = []
        if not isinstance(generated_images, list):
            generated_images = list(generated_images) if generated_images else []
        
        # CRITICAL: Always read the LATEST existing images from database right before combining
        # This prevents race conditions where the job might have been updated by another process
        # (e.g., favorite toggle, migration, etc.) after we started processing
        current_job = self.dashboard_storage.get_job(batch_id)
        if not current_job:
            self.web_logger.error(f"Job {batch_id} not found in database during _update_job_with_results")
            final_images = generated_images
        else:
            # Check if this is an additional generation (generate more)
            # We detect this by:
            # 1. Checking if _additional_quantity attribute exists (set during generate_more)
            # 2. OR checking if the job has existing images AND we're generating a small number of new images
            #    relative to existing (this indicates we're adding to existing images, not replacing them)
            has_additional_attr = (
                hasattr(self, '_additional_quantity') and 
                getattr(self, '_additional_quantity', None) is not None
            )
            
            existing_images = current_job.get('generated_images', [])
            if existing_images is None:
                existing_images = []
            if not isinstance(existing_images, list):
                existing_images = list(existing_images) if existing_images else []
            
            existing_count = len(existing_images)
            new_count = len(generated_images)
            
            # If job has existing images and we're generating new images, check if this is additional generation:
            # - If new_count is much less than existing_count, it's likely additional (e.g., 1 new vs 16 existing)
            # - If new_count is similar to existing_count, it might be a retry/regeneration
            # - We also check the attribute as a definitive indicator
            is_likely_additional = False
            if existing_count > 0 and new_count > 0:
                # If new images are less than existing, it's definitely additional
                # Also check if new_count is less than 50% of existing_count (to catch cases like 5 new vs 10 existing)
                ratio = new_count / existing_count if existing_count > 0 else 0
                is_likely_additional = (
                    new_count < existing_count or 
                    (ratio < 0.5 and existing_count >= 5)  # If existing >= 5 and new < 50%, likely additional
                )
                # Also check if status was 'running' (set during generate_more)
                if current_job.get('status') == 'running':
                    is_likely_additional = True
            
            is_additional_generation = has_additional_attr or is_likely_additional
            
            # existing_images and counts are already set above, no need to get them again
            
            # Log sample IDs for debugging
            existing_sample_ids = [img.get('id', 'no-id') for img in existing_images[:3]] if existing_images else []
            new_sample_ids = [img.get('id', 'no-id') for img in generated_images[:3]] if generated_images else []
            
            self.web_logger.info(
                f"_update_job_with_results for batch {batch_id}: "
                f"has_additional_attr={has_additional_attr}, "
                f"is_likely_additional={is_likely_additional}, "
                f"is_additional_generation={is_additional_generation}, "
                f"existing_images_from_db={existing_count} (sample IDs: {existing_sample_ids}), "
                f"new_images={new_count} (sample IDs: {new_sample_ids}), "
                f"job_status={current_job.get('status')}, "
                f"ratio={new_count/existing_count if existing_count > 0 else 0:.2f}"
            )
            
            # For additional generations, we MUST combine existing images with new ones
            # BUT: Only combine if this is actually an additional generation (generate more)
            # For regular batches that are just completing, we should NOT combine with existing images
            # because those existing images might be from a previous failed attempt or stale data
            if is_additional_generation:
                # This is a "generate more" request - we must preserve existing images
                if existing_count > 0:
                    # Check for duplicates by comparing image IDs
                    existing_ids = {img.get('id') for img in existing_images if img.get('id')}
                    new_ids = {img.get('id') for img in generated_images if img.get('id')}
                    duplicate_ids = existing_ids & new_ids
                    
                    if duplicate_ids:
                        self.web_logger.warning(
                            f"Found {len(duplicate_ids)} duplicate image IDs between existing and new images "
                            f"for batch {batch_id}. Sample duplicates: {list(duplicate_ids)[:3]}"
                        )
                        # Filter out duplicates from new images
                        filtered_new_images = [
                            img for img in generated_images 
                            if img.get('id') not in existing_ids
                        ]
                        self.web_logger.info(
                            f"Filtered out {len(generated_images) - len(filtered_new_images)} duplicate images. "
                            f"Combining {existing_count} existing with {len(filtered_new_images)} new images."
                        )
                        generated_images = filtered_new_images
                        new_count = len(generated_images)
                    
                    # CRITICAL CHECK: If new_count >= existing_count and all existing IDs are in new IDs,
                    # then the new images already include the existing ones - don't combine!
                    if new_count >= existing_count and existing_ids and existing_ids.issubset(new_ids):
                        self.web_logger.warning(
                            f"All {existing_count} existing images appear to be already included in the {new_count} new images "
                            f"for batch {batch_id}. Using only new images to avoid duplication."
                        )
                        final_images = generated_images
                    else:
                        # Combine existing images with new images
                        combined_images = list(existing_images) + list(generated_images)
                        self.web_logger.info(
                            f"Combining {existing_count} existing images from database with {new_count} new images "
                            f"for batch {batch_id}. Total will be {len(combined_images)} images."
                        )
                        final_images = combined_images
                else:
                    # This shouldn't happen for additional generations, but handle gracefully
                    self.web_logger.warning(
                        f"No existing images found in database for additional generation batch {batch_id}. "
                        f"Using only {new_count} new images."
                    )
                    final_images = generated_images
            else:
                # Regular batch - use only the newly generated images
                # Don't combine with existing images in database (they might be stale or from a failed attempt)
                self.web_logger.info(
                    f"Regular batch completion for {batch_id}: using {new_count} newly generated images "
                    f"(ignoring {existing_count} existing images in database if any)"
                )
                final_images = generated_images
        
        # Log final image count before saving
        final_count = len(final_images)
        self.web_logger.info(f"Saving {final_count} total images to database for batch {batch_id}")
        
        # Save the final images with status='completed'
        update_success = self.dashboard_storage.update_job(
            batch_id, 
            status='completed', 
            progress=100, 
            generated_images=final_images
        )
        
        if not update_success:
            self.web_logger.error(f"Failed to update job {batch_id} with results")
            return
        
        # Verify the save by reading back from database immediately
        verify_job = self.dashboard_storage.get_job(batch_id)
        if verify_job:
            saved_images = verify_job.get('generated_images', [])
            saved_count = len(saved_images) if isinstance(saved_images, list) else 0
            self.web_logger.info(f"Verified: {saved_count} images saved to database for batch {batch_id}")
            
            if saved_count != final_count:
                self.web_logger.error(
                    f"Image count mismatch for batch {batch_id}: expected {final_count}, "
                    f"but database has {saved_count}. Attempting to re-save..."
                )
                # Try to re-save with the correct count
                retry_success = self.dashboard_storage.update_job(batch_id, generated_images=final_images)
                if retry_success:
                    # Verify again
                    verify_job2 = self.dashboard_storage.get_job(batch_id)
                    if verify_job2:
                        saved_images2 = verify_job2.get('generated_images', [])
                        saved_count2 = len(saved_images2) if isinstance(saved_images2, list) else 0
                        if saved_count2 == final_count:
                            self.web_logger.info(f"Successfully re-saved {saved_count2} images for batch {batch_id}")
                        else:
                            self.web_logger.error(
                                f"CRITICAL: Failed to save correct image count for batch {batch_id}. "
                                f"Expected {final_count}, got {saved_count2} after re-save. "
                                f"This indicates a database or serialization issue."
                            )
                else:
                    self.web_logger.error(f"Failed to re-save images for batch {batch_id}")
            else:
                self.web_logger.info(f"Successfully saved and verified {final_count} images for batch {batch_id}")
        else:
            self.web_logger.error(f"Could not verify save for batch {batch_id} - job not found after update")
    
    async def _process_batch(self, batch_id: str):
        """Process a batch job using the CLI service."""
        job = self.dashboard_storage.get_job(batch_id)
        if not job:
            self.web_logger.error(f"Job {batch_id} not found during processing")
            return
        
        try:
            output_dir = Path('volatile/output')
            output_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = str(output_dir / f"{timestamp}_result_001.jpg")
            
            # Determine how many images to generate
            if hasattr(self, '_additional_quantity'):
                # This is an additional generation request - only generate the additional quantity
                quantity_to_generate = self._additional_quantity
                self.web_logger.info(f"Processing additional {quantity_to_generate} images for batch {batch_id}")
            else:
                # This is a new batch - generate the full quantity
                quantity_to_generate = job['quantity']
                self.web_logger.info(f"Processing batch {batch_id} with {quantity_to_generate} images")
            
            base_url = self._get_base_url(batch_id)
            
            # Check if this is a matrix batch
            matrix_combinations = job.get('matrix_combinations', [])
            if matrix_combinations:
                # Process matrix combinations
                # For new batches, job['quantity'] is the total across all combinations;
                # convert to per-combination before passing down.
                # For additional generation, self._additional_quantity is already per-combination.
                if not hasattr(self, '_additional_quantity'):
                    quantity_to_generate = quantity_to_generate // len(matrix_combinations)
                self.web_logger.info(f"Processing matrix batch {batch_id} with {len(matrix_combinations)} combinations, {quantity_to_generate} images per combination")
                await self._process_matrix_batch(batch_id, matrix_combinations, quantity_to_generate, base_url)
            else:
                # Process single combination (legacy)
                cad_design = job.get('cad_design', {}).get('path') if 'cad_design' in job else None

                result = await self.cli_service.merge_swatch_batch(
                    model_image=job['model']['path'], swatch_image=job['swatch']['path'],
                    instructions=job['instructions'], quantity=quantity_to_generate,
                    output_path=output_path, batch_id=batch_id, base_url=base_url,
                    timeout_minutes=job.get('timeout_minutes', 4),
                    cad_design=cad_design
                )
                
                if 'error' in result:
                    self._handle_processing_error(batch_id, result)
                else:
                    if 'results' in result:
                        generated_images = self._process_successful_results(batch_id, result, output_path)
                        if generated_images:
                            self._update_job_with_results(batch_id, generated_images)
                        else:
                            error_msg = 'No images were successfully generated'
                            self.web_logger.error(f"Batch {batch_id}: {error_msg}")
                            self.dashboard_storage.update_job(batch_id, status='failed', error_message=error_msg, progress=0)
                    
        except Exception as e:
            error_msg = f"Unexpected error processing batch {batch_id}: {str(e)}"
            self.web_logger.error(error_msg, exc_info=True)
            self.dashboard_storage.update_job(batch_id, status='failed', error_message=error_msg, progress=0)
        
        if batch_id in self.processing_threads:
            del self.processing_threads[batch_id]
    
    async def _process_matrix_batch(self, batch_id: str, matrix_combinations: List[Dict], quantity_per_combination: int, base_url: str):
        """Process a matrix batch with multiple model/swatch combinations."""
        try:
            job = self.dashboard_storage.get_job(batch_id)
            if not job:
                self.web_logger.error(f"Job {batch_id} not found during matrix processing")
                return
            
            all_generated_images = []
            total_combinations = len(matrix_combinations)
            
            self.web_logger.info(f"Starting matrix processing for {total_combinations} combinations with {quantity_per_combination} images per combination")
            
            for i, combination in enumerate(matrix_combinations):
                try:
                    # Update progress
                    progress = int((i / total_combinations) * 100)
                    self.dashboard_storage.update_job(batch_id, progress=progress)
                    
                    model = combination['model']
                    swatch_combo = combination['swatch_combo']
                    # Use quantity_per_combination parameter instead of images_count from combination
                    # This ensures we only generate the requested additional quantity when generating more
                    images_to_generate = quantity_per_combination
                    
                    self.web_logger.info(f"Processing combination {i+1}/{total_combinations}: Model {model['name']} + Swatch {swatch_combo['name']} - generating {images_to_generate} images")
                    
                    # Create output path for this combination
                    output_dir = Path('volatile/output')
                    output_dir.mkdir(parents=True, exist_ok=True)
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    output_path = str(output_dir / f"{timestamp}_matrix_{i+1}_result_001.jpg")
                    
                    # Get CAD design if available
                    cad_design = swatch_combo.get('cad_image_path')
                    
                    # Process this combination
                    result = await self.cli_service.merge_swatch_batch(
                        model_image=model['file_path'],
                        swatch_image=swatch_combo['swatch_image_path'],
                        instructions=job['instructions'],
                        quantity=images_to_generate,
                        output_path=output_path,
                        batch_id=batch_id,
                        base_url=base_url,
                        timeout_minutes=job.get('timeout_minutes', 4),
                        cad_design=cad_design
                    )
                    
                    if 'error' in result:
                        self.web_logger.error(f"Error processing combination {i+1}: {result['error']}")
                        continue
                    
                    if 'results' in result:
                        # Process results for this combination
                        # Pass combination_index to ensure unique image IDs
                        combination_images = self._process_successful_results(
                            batch_id, result, output_path, 
                            swatch_combo_id=swatch_combo['id'],
                            combination_index=i + 1
                        )
                        if combination_images:
                            # Add combination info to each image
                            for img in combination_images:
                                img['combination_info'] = {
                                    'model_id': model['id'],
                                    'model_name': model['name'],
                                    'swatch_combo_id': swatch_combo['id'],
                                    'swatch_name': swatch_combo['name'],
                                    'combination_index': i + 1
                                }
                                # Also add swatch_combo_id at top level for easy filtering
                                img['swatch_combo_id'] = swatch_combo['id']
                            all_generated_images.extend(combination_images)
                            self.web_logger.info(f"Generated {len(combination_images)} images for combination {i+1}")
                        else:
                            self.web_logger.warning(f"No images generated for combination {i+1}")
                    else:
                        self.web_logger.warning(f"No results for combination {i+1}")
                        
                except Exception as e:
                    self.web_logger.error(f"Error processing combination {i+1}: {str(e)}", exc_info=True)
                    continue
            
            # Update job with all generated images
            if all_generated_images:
                self.web_logger.info(f"Matrix batch {batch_id} completed: {len(all_generated_images)} total images generated")
                self._update_job_with_results(batch_id, all_generated_images)
            else:
                error_msg = 'No images were successfully generated in matrix batch'
                self.web_logger.error(f"Matrix batch {batch_id}: {error_msg}")
                self.dashboard_storage.update_job(batch_id, status='failed', error_message=error_msg, progress=0)
                
        except Exception as e:
            error_msg = f"Unexpected error processing matrix batch {batch_id}: {str(e)}"
            self.web_logger.error(error_msg, exc_info=True)
            self.dashboard_storage.update_job(batch_id, status='failed', error_message=error_msg, progress=0)
    
    def get_job(self, batch_id: str) -> Optional[Dict[str, Any]]:
        """Get a job by ID."""
        return self.dashboard_storage.get_job(batch_id)
    
    def get_recent_jobs(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent jobs."""
        return self.dashboard_storage.get_recent_jobs(limit=limit)
    
    def get_job_history(self) -> List[Dict[str, Any]]:
        """Get all job history from dashboard storage (not database logs)."""
        return self.dashboard_storage.get_all_jobs()
    
    def get_stats(self) -> Dict[str, int]:
        """Get processing statistics."""
        return self.dashboard_storage.get_stats()
    
    def toggle_favorite(self, batch_id: str, image_id: str) -> bool:
        """Toggle favorite status of an image."""
        return self.dashboard_storage.toggle_favorite(batch_id, image_id)
    
    def _check_user_image_limits(self, user_email: str, additional_quantity: int) -> tuple[bool, str]:
        """Check if user would exceed image limits."""
        today = datetime.now().date().isoformat()
        
        with self.dashboard_storage._get_db() as conn:
            cursor = conn.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN DATE(created_at) = ? THEN json_array_length(generated_images) ELSE 0 END), 0) as today_count,
                    COALESCE(SUM(json_array_length(generated_images)), 0) as total_count
                FROM dashboard_jobs
                WHERE user_email = ? AND generated_images IS NOT NULL
            """, (today, user_email))

            images_today, images_total = cursor.fetchone()

            if images_today + additional_quantity > CONFIG.MAX_IMAGES_PER_USER_PER_DAY:
                return False, f"Daily limit exceeded: {images_today + additional_quantity} > {CONFIG.MAX_IMAGES_PER_USER_PER_DAY}"

            if images_total + additional_quantity > CONFIG.MAX_TOTAL_IMAGES_PER_USER:
                return False, f"Total limit exceeded: {images_total + additional_quantity} > {CONFIG.MAX_TOTAL_IMAGES_PER_USER}"

            return True, ""
    
    def retry_batch(self, batch_id: str) -> bool:
        """Retry a failed batch."""
        job = self.dashboard_storage.get_job(batch_id)
        if not job or job['status'] != 'failed':
            self.web_logger.warning(f"Attempted to retry batch {batch_id} with status {job.get('status', 'unknown') if job else 'not found'}")
            return False
        
        user_email = job.get('user_email')
        if user_email:
            batch_quantity = job.get('quantity', 0)
            can_proceed, error_msg = self._check_user_image_limits(user_email, batch_quantity)
            
            if not can_proceed:
                self.web_logger.warning(f"User {user_email} would exceed limits on retry: {error_msg}")
                return False
        
        self.web_logger.info(f"Retrying failed batch {batch_id}")
        
        self.dashboard_storage.update_job(
            batch_id, status='pending', progress=0, error_message=None, generated_images=[]
        )
        
        return self.start_processing(batch_id)
    
    def get_queue_position(self, batch_id: str) -> Optional[int]:
        """Get the position of a batch in the queue."""
        if not self.queue_manager:
            return None
        return self.queue_manager.get_position_in_queue(batch_id)
    
    def get_queue_status(self) -> List[Dict[str, Any]]:
        """Get current queue status."""
        if not self.queue_manager:
            return []
        return self.queue_manager.get_queue_status()
    
    def remove_from_queue(self, batch_id: str) -> bool:
        """Remove a batch job from the queue."""
        if not self.queue_manager:
            return False
        return self.queue_manager.remove_from_queue(batch_id)
    
    def generate_more(self, batch_id: str, quantity: int) -> bool:
        """Generate additional images for a batch."""
        job = self.dashboard_storage.get_job(batch_id)
        if not job or job['status'] != 'completed':
            self.web_logger.warning(f"Attempted to generate more for batch {batch_id} with status {job.get('status', 'unknown') if job else 'not found'}")
            return False
        
        user_email = job.get('user_email')
        if user_email:
            can_proceed, error_msg = self._check_user_image_limits(user_email, quantity)
            
            if not can_proceed:
                self.web_logger.warning(f"User {user_email} would exceed limits: {error_msg}")
                return False
        
        self.web_logger.info(f"Generating {quantity} additional images for batch {batch_id}")
        
        existing_images = job.get('generated_images', [])
        # Ensure existing_images is a list and not None
        if existing_images is None:
            existing_images = []
        if not isinstance(existing_images, list):
            self.web_logger.warning(f"Existing images for batch {batch_id} is not a list: {type(existing_images)}, converting...")
            existing_images = list(existing_images) if existing_images else []
        
        self.web_logger.info(f"Batch {batch_id} has {len(existing_images)} existing images that will be preserved")
        
        # Log existing image IDs for verification
        if existing_images:
            existing_ids = [img.get('id', 'no-id') for img in existing_images[:5]]  # Log first 5 IDs
            self.web_logger.info(f"Sample existing image IDs for batch {batch_id}: {existing_ids}")
        
        original_quantity = job['quantity']
        total_quantity = original_quantity + quantity  # Calculate total quantity
        
        # Store existing images count in a metadata field or ensure they're preserved
        # We'll pass existing_images to the thread function and also preserve in database
        self.web_logger.info(f"Updating batch {batch_id} status to 'running' while preserving {len(existing_images)} existing images")
        
        # IMPORTANT: Preserve existing images in database BEFORE starting processing
        # This ensures they're available even if thread context is lost
        update_result = self.dashboard_storage.update_job(
            batch_id, 
            quantity=total_quantity, 
            status='running',
            generated_images=existing_images  # Explicitly preserve existing images
        )
        
        if not update_result:
            self.web_logger.error(f"Failed to update batch {batch_id} status to 'running'")
            return False
        
        # Verify the images were preserved in database
        verify_job = self.dashboard_storage.get_job(batch_id)
        if verify_job:
            verified_images = verify_job.get('generated_images', [])
            verified_count = len(verified_images) if isinstance(verified_images, list) else 0
            self.web_logger.info(f"Verified: {verified_count} images preserved in database for batch {batch_id} before processing")
            if verified_count != len(existing_images):
                self.web_logger.error(
                    f"Image count mismatch after status update for batch {batch_id}: "
                    f"expected {len(existing_images)}, but database has {verified_count}. "
                    f"This is a critical error - images may be lost!"
                )
                # Try to fix it by updating again
                self.dashboard_storage.update_job(batch_id, generated_images=existing_images)
                self.web_logger.warning(f"Attempted to re-save {len(existing_images)} existing images to database")
        
        thread = threading.Thread(target=self._process_additional_images, args=(batch_id, quantity, existing_images))
        thread.daemon = True
        thread.start()
        
        return True
    
    def _process_additional_images(self, batch_id: str, additional_quantity: int, existing_images: List[Dict[str, Any]]):
        """Process additional images for a batch."""
        # Ensure existing_images is a list and make a copy to avoid reference issues
        if existing_images is None:
            existing_images = []
        if not isinstance(existing_images, list):
            existing_images = list(existing_images) if existing_images else []
        
        # Make a deep copy to ensure we don't accidentally modify the original
        import copy
        self._temp_existing_images = copy.deepcopy(existing_images)
        self._additional_quantity = additional_quantity 
        
        self.web_logger.info(
            f"Processing {additional_quantity} additional images for batch {batch_id}, "
            f"preserving {len(self._temp_existing_images)} existing images. "
            f"_temp_existing_images set with {len(self._temp_existing_images)} images, "
            f"_additional_quantity set to {self._additional_quantity}"
        )
        
        # Log sample image IDs for verification
        if self._temp_existing_images:
            sample_ids = [img.get('id', 'no-id') for img in self._temp_existing_images[:3]]
            self.web_logger.info(f"Sample existing image IDs in _temp_existing_images: {sample_ids}")
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._process_batch(batch_id))
        except Exception as e:
            self.web_logger.error(f"Error processing additional images for batch {batch_id}: {str(e)}", exc_info=True)
        finally:
            loop.close()
            if hasattr(self, '_temp_existing_images'):
                delattr(self, '_temp_existing_images')
            if hasattr(self, '_additional_quantity'):
                delattr(self, '_additional_quantity')