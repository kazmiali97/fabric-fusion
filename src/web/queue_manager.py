"""
Queue manager for FIFO batch processing.
"""

import time
import logging
import threading
from typing import Dict, Any, List, Optional
from datetime import datetime


class QueueManager:
    """Manages FIFO queue for batch job processing."""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, *args, **kwargs):
        """Singleton pattern to ensure only one queue manager exists."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, dashboard_storage=None, batch_manager=None, config=None):
        """Initialize the queue manager."""
        # Only initialize once
        if hasattr(self, '_initialized'):
            return
            
        self.dashboard_storage = dashboard_storage
        self.batch_manager = batch_manager
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        # Queue management
        self._running = False
        self._worker_thread = None
        self._worker_lock = threading.Lock()
        self._wake_event = threading.Event()  # Signalled when a job is added so worker wakes immediately
        
        self._initialized = True
        
    def start(self):
        """Start the queue worker."""
        with self._worker_lock:
            if self._running:
                self.logger.info("Queue manager is already running")
                return
                
            self._running = True
            self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
            self._worker_thread.start()
            self.logger.info("Queue manager started")
    
    def stop(self):
        """Stop the queue worker."""
        with self._worker_lock:
            if not self._running:
                return
                
            self._running = False
            if self._worker_thread and self._worker_thread.is_alive():
                self._worker_thread.join(timeout=5)
            self.logger.info("Queue manager stopped")
    
    def add_to_queue(self, batch_id: str) -> int:
        """
        Add a batch job to the queue.
        
        Args:
            batch_id: The batch ID to add to queue
            
        Returns:
            Queue position (1-based)
        """
        if not self.dashboard_storage:
            self.logger.error("Dashboard storage not initialized")
            return -1
            
        try:
            # Get next queue position
            position = self.dashboard_storage.get_next_queue_position()
            
            # Update job with queue information
            self.dashboard_storage.update_job(
                batch_id,
                status='queued',
                queue_position=position,
                queued_at=datetime.utcnow().isoformat()
            )
            
            self.logger.info(f"Added batch {batch_id} to queue at position {position}")
            self._wake_event.set()  # Wake worker so it picks up the job without waiting for poll interval
            return position
            
        except Exception as e:
            self.logger.error(f"Error adding batch {batch_id} to queue: {str(e)}", exc_info=True)
            return -1
    
    def get_queue_status(self) -> List[Dict[str, Any]]:
        """
        Get current queue status.
        
        Returns:
            List of queued jobs with their positions
        """
        if not self.dashboard_storage:
            return []
            
        try:
            return self.dashboard_storage.get_queued_jobs()
        except Exception as e:
            self.logger.error(f"Error getting queue status: {str(e)}", exc_info=True)
            return []
    
    def get_position_in_queue(self, batch_id: str) -> Optional[int]:
        """
        Get the position of a specific batch in the queue.
        
        Args:
            batch_id: The batch ID to check
            
        Returns:
            Queue position (1-based) or None if not in queue
        """
        if not self.dashboard_storage:
            return None
            
        try:
            job = self.dashboard_storage.get_job(batch_id)
            if job and job.get('status') == 'queued':
                return job.get('queue_position')
            return None
        except Exception as e:
            self.logger.error(f"Error getting position for batch {batch_id}: {str(e)}", exc_info=True)
            return None
    
    def remove_from_queue(self, batch_id: str) -> bool:
        """
        Remove a batch job from the queue.
        
        Args:
            batch_id: The batch ID to remove
            
        Returns:
            True if successfully removed, False otherwise
        """
        if not self.dashboard_storage:
            return False
            
        try:
            job = self.dashboard_storage.get_job(batch_id)
            if not job or job.get('status') != 'queued':
                self.logger.warning(f"Attempted to remove batch {batch_id} from queue, but it's not queued")
                return False
            
            # Update job status and clear queue position
            self.dashboard_storage.update_job(
                batch_id,
                status='cancelled',
                queue_position=None,
                queued_at=None
            )
            
            # Reorder remaining queue positions
            self._reorder_queue()
            
            self.logger.info(f"Removed batch {batch_id} from queue")
            return True
            
        except Exception as e:
            self.logger.error(f"Error removing batch {batch_id} from queue: {str(e)}", exc_info=True)
            return False
    
    def _worker_loop(self):
        """Main worker loop that processes jobs from the queue."""
        self.logger.info("Queue worker started")
        
        poll_interval = getattr(self.config, 'QUEUE_POLL_INTERVAL', 2) if self.config else 2
        max_concurrent = getattr(self.config, 'MAX_CONCURRENT_WORKERS', 1) if self.config else 1
        
        while self._running:
            try:
                # Get currently running jobs count
                running_jobs = self.dashboard_storage.get_running_jobs_count() if self.dashboard_storage else 0
                
                # Process next job if we have capacity
                if running_jobs < max_concurrent:
                    next_job = self._get_next_job()
                    if next_job:
                        self._process_job(next_job)
                
                # Wait for next poll or until woken by new job (avoids delay when batch is added)
                self._wake_event.clear()
                self._wake_event.wait(timeout=poll_interval)
                
            except Exception as e:
                self.logger.error(f"Error in queue worker loop: {str(e)}", exc_info=True)
                # Sleep longer on error to avoid tight error loops
                time.sleep(poll_interval * 2)
        
        self.logger.info("Queue worker stopped")
    
    def _get_next_job(self) -> Optional[Dict[str, Any]]:
        """Get the next job from the queue."""
        if not self.dashboard_storage:
            return None
            
        try:
            queued_jobs = self.dashboard_storage.get_queued_jobs()
            if not queued_jobs:
                return None
            
            # Return job with lowest queue position (FIFO)
            return min(queued_jobs, key=lambda job: job.get('queue_position', float('inf')))
            
        except Exception as e:
            self.logger.error(f"Error getting next job from queue: {str(e)}", exc_info=True)
            return None
    
    def _process_job(self, job: Dict[str, Any]):
        """
        Process a job from the queue.
        
        Args:
            job: Job dictionary from queue
        """
        batch_id = job.get('id')
        if not batch_id:
            self.logger.error("Job missing batch ID")
            return
            
        try:
            # Update job status to running
            self.dashboard_storage.update_job(
                batch_id,
                status='running',
                started_at=datetime.utcnow().isoformat(),
                queue_position=None,  # Clear queue position when starting
                queued_at=None
            )
            
            self.logger.info(f"Started processing batch {batch_id} from queue")
            
            # Start processing in a separate thread (non-blocking)
            process_thread = threading.Thread(
                target=self._process_job_async,
                args=(batch_id,),
                daemon=True
            )
            process_thread.start()
            
        except Exception as e:
            self.logger.error(f"Error starting processing for batch {batch_id}: {str(e)}", exc_info=True)
            # Mark job as failed
            self.dashboard_storage.update_job(
                batch_id,
                status='failed',
                error_message=f"Failed to start processing: {str(e)}",
                queue_position=None,
                queued_at=None
            )
    
    def _process_job_async(self, batch_id: str):
        """
        Asynchronously process a job using the existing batch manager.
        
        Args:
            batch_id: The batch ID to process
        """
        if not self.batch_manager:
            self.logger.error("Batch manager not initialized")
            return
            
        try:
            # Use existing batch processing logic
            # This will handle the actual image generation and update job status
            self.batch_manager._process_batch_sync(batch_id)
            
        except Exception as e:
            self.logger.error(f"Error in async processing for batch {batch_id}: {str(e)}", exc_info=True)
            # Ensure job is marked as failed if processing fails
            if self.dashboard_storage:
                self.dashboard_storage.update_job(
                    batch_id,
                    status='failed',
                    error_message=f"Processing failed: {str(e)}"
                )
        finally:
            # Wake worker so it immediately picks the next queued job instead of waiting for poll
            self._wake_event.set()
    
    def _reorder_queue(self):
        """Reorder queue positions to maintain sequential numbering."""
        if not self.dashboard_storage:
            return
            
        try:
            queued_jobs = self.dashboard_storage.get_queued_jobs()
            # Sort by current queue position
            queued_jobs.sort(key=lambda job: job.get('queue_position', float('inf')))
            
            # Reassign sequential positions
            for i, job in enumerate(queued_jobs, 1):
                self.dashboard_storage.update_job(
                    job['id'],
                    queue_position=i
                )
                
            self.logger.debug(f"Reordered queue with {len(queued_jobs)} jobs")
            
        except Exception as e:
            self.logger.error(f"Error reordering queue: {str(e)}", exc_info=True)
    
    def get_queue_stats(self) -> Dict[str, int]:
        """
        Get queue statistics.
        
        Returns:
            Dictionary with queue statistics
        """
        if not self.dashboard_storage:
            return {}
            
        try:
            queued_count = len(self.dashboard_storage.get_queued_jobs())
            running_count = self.dashboard_storage.get_running_jobs_count()
            
            return {
                'queued': queued_count,
                'running': running_count,
                'total_in_progress': queued_count + running_count
            }
            
        except Exception as e:
            self.logger.error(f"Error getting queue stats: {str(e)}", exc_info=True)
            return {}