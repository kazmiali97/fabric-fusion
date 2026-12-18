"""
Core image processing functionality for fabric fusion operations.
"""

import asyncio
import time
import datetime
import os
import os.path
import shutil
from typing import Dict, Any, Optional, Tuple
from pathlib import Path
import logging
from src.config_apply import CONFIG

from .image_processing_helper_util import (
    get_image_dimensions,
    validate_image_dimensions,
    validate_image_for_api,
    get_image_url,
    call_segmind_api,
    call_gemini_api,
    download_image,
    extract_garment_type,
    predict_processing_time,
    _load_image_bytes_and_mime
)
from .image_size_validator import ImageSizeValidator

# Conditional import for image critique functionality
try:
    from .image_critique_module import ImageCritique
    CRITIQUE_AVAILABLE = True
except ImportError:
    CRITIQUE_AVAILABLE = False
    ImageCritique = None


class ImageProcessor:
    """Core image processing functionality for fabric fusion operations."""
    
    def __init__(self):
        """Initialize the image processor."""
        self.logger = logging.getLogger(__name__)
        self._setup_provider_config()
        self._setup_segmind_config()
        self._setup_gemini_config()
        self._setup_critique_system()
    
    def _setup_provider_config(self):
        """Setup image provider configuration."""
        if CONFIG and hasattr(CONFIG, 'IMAGE_PROVIDER'):
            self.image_provider = CONFIG.IMAGE_PROVIDER.lower()
        else:
            self.image_provider = os.getenv("IMAGE_PROVIDER", "segmind").lower()
    
    def _setup_segmind_config(self):
        """Setup Segmind API configuration. Prefer CONFIG but fall back to os.environ when CONFIG value is empty."""
        url = None
        if CONFIG and hasattr(CONFIG, "SEGMIND_API_URL") and CONFIG.SEGMIND_API_URL:
            url = CONFIG.SEGMIND_API_URL
        self.segmind_api_url = url or os.getenv("SEGMIND_API_URL") or "https://api.segmind.com/workflows/678c9d596426baad7e539397-v4"

        segmind_key = None
        if CONFIG and hasattr(CONFIG, "SEGMIND_API_KEY") and CONFIG.SEGMIND_API_KEY:
            segmind_key = CONFIG.SEGMIND_API_KEY
        self.segmind_api_key = segmind_key or os.getenv("SEGMIND_API_KEY")
    
    def _setup_gemini_config(self):
        """Setup Gemini API configuration. Prefer CONFIG but fall back to os.environ when CONFIG value is empty (e.g. .env missing in container)."""
        gemini_key = None
        if CONFIG and hasattr(CONFIG, "GEMINI_API_KEY") and CONFIG.GEMINI_API_KEY:
            gemini_key = CONFIG.GEMINI_API_KEY
        self.gemini_api_key = gemini_key or os.getenv("GEMINI_API_KEY")

        if CONFIG and hasattr(CONFIG, "GEMINI_IMAGE_MODEL") and CONFIG.GEMINI_IMAGE_MODEL:
            self.gemini_image_model = CONFIG.GEMINI_IMAGE_MODEL
        else:
            self.gemini_image_model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3-pro-image-preview")

        if CONFIG and hasattr(CONFIG, "GEMINI_CONTENT_MODEL") and CONFIG.GEMINI_CONTENT_MODEL:
            self.gemini_content_model = CONFIG.GEMINI_CONTENT_MODEL
        else:
            self.gemini_content_model = os.getenv("GEMINI_CONTENT_MODEL", "gemini-1.5-flash")
    
    def _setup_critique_system(self):
        """Setup image critique system."""
        critique_enabled = getattr(CONFIG, 'ENABLE_IMAGE_CRITIQUE', False)
        if CRITIQUE_AVAILABLE and critique_enabled:
            self.critique_system = ImageCritique(self.logger)
            self.logger.info("Image critique system initialized")
        else:
            self.critique_system = None
            if not critique_enabled:
                self.logger.info("Image critique disabled (ENABLE_IMAGE_CRITIQUE=False)")
            else:
                self.logger.warning("Image critique system not available")
        
        # Disabled auto-resizing of generated images
        auto_resize = False  # Force disable auto-resizing regardless of config
        self.size_validator = ImageSizeValidator(self.logger, auto_resize=auto_resize)
    
    def get_image_dimensions(self, image_path: str):
        """Wrapper for the simplified_dm function."""
        return get_image_dimensions(image_path)
    
    def validate_image_dimensions(self, image_path: str, max_width: int, max_height: int, image_type: str = "image") -> None:
        """Wrapper for the simplified_dm function."""
        return validate_image_dimensions(image_path, max_width, max_height, image_type)
    
    def validate_image_for_api(self, image_path: str, image_type: str = "image") -> None:
        """Wrapper for the simplified_dm function."""
        return validate_image_for_api(image_path, image_type)
    
    def _get_image_url(self, image_path: str, base_url: str = None) -> str:
        """Wrapper for the simplified_dm function."""
        return get_image_url(image_path, base_url)
    
    async def _call_segmind_api(self, model_image: str, swatch_image: str, garment_type: str = "shirt", timeout_minutes: int = 4) -> str:
        """Wrapper for the simplified_dm function."""
        return await call_segmind_api(
            model_image, 
            swatch_image, 
            garment_type, 
            timeout_minutes,
            self.segmind_api_key,
            self.segmind_api_url
        )


    
    async def _download_image(self, image_url: str, output_path: str) -> None:
        """Wrapper for the simplified_dm function."""
        return await download_image(image_url, output_path)
    
    def _extract_garment_type(self, instructions: str) -> str:
        """Wrapper for the simplified_dm function."""
        return extract_garment_type(instructions)
    
    async def merge_swatch_batch(
        self,
        model_image: str,
        swatch_image: str,
        cad_design: Optional[str] = None,
        instructions: str = "",
        quantity: int = 1,
        output_path: str = "",
        log_message: Optional[str] = None,
        batch_id: Optional[str] = None,
        model_is_url: bool = False,
        swatch_is_url: bool = False,
        cad_is_url: bool = False,
        timeout_minutes: int = 4
    ) -> Dict[str, Any]:
        """Process a batch of fabric fusion operations.
        Args:
            model_image: Path to the model image
            swatch_image: Path to the swatch image
            cad_design: Optional path to the CAD design file
            instructions: Instructions for the merge
            quantity: Number of images to generate
            output_path: Path to save output images
            log_message: Optional log message
            batch_id: Optional batch ID
            model_is_url: Whether model_image is a URL
            swatch_is_url: Whether swatch_image is a URL
            cad_is_url: Whether cad_design is a URL
            timeout_minutes: Timeout in minutes
            
        Returns:
            Dict containing batch results
        """
        batch_id = self._ensure_batch_id(batch_id)
        batch_start_time = self._get_batch_start_time()
        
        # Validate input files
        self._validate_input_files(model_image, swatch_image, model_is_url, swatch_is_url, cad_design, cad_is_url)
        
        results = await self._process_batch_items(
            model_image, swatch_image, instructions, quantity, 
            output_path, log_message, model_is_url, swatch_is_url, timeout_minutes,
            cad_design, cad_is_url
        )
        
        # Create batch result with proper file URLs
        model_url = get_image_url(model_image) if not model_is_url else model_image
        swatch_url = get_image_url(swatch_image) if not swatch_is_url else swatch_image
        cad_url = get_image_url(cad_design) if cad_design and not cad_is_url else cad_design
        
        return self._create_batch_result(
            batch_id, batch_start_time, model_url, swatch_url, 
            instructions, quantity, results, log_message, cad_url
        )
    
    def _ensure_batch_id(self, batch_id: Optional[str]) -> str:
        """Ensure batch ID exists, generate if needed."""
        if batch_id is None:
            import uuid
            batch_id = str(uuid.uuid4())
        return batch_id
    
    def _get_batch_start_time(self) -> str:
        """Get current UTC timestamp for batch start."""
        return datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    def _validate_input_files(self, model_image: str, swatch_image: str, model_is_url: bool, swatch_is_url: bool, 
                              cad_design: Optional[str] = None, cad_is_url: bool = False) -> None:
        """Validate input files exist if they are local paths."""
        if not Path(model_image).exists() and not model_is_url:
            raise FileNotFoundError(f"Model image not found: {model_image}")
        if not Path(swatch_image).exists() and not swatch_is_url:
            raise FileNotFoundError(f"Swatch image not found: {swatch_image}")
        if cad_design:
            if not Path(cad_design).exists() and not cad_is_url:
                raise FileNotFoundError(f"CAD design file not found: {cad_design}")
            if not cad_is_url:
                from .image_processing_helper_util import validate_cad_file
                validate_cad_file(cad_design)
    
    async def _process_batch_items(
        self, model_image: str, swatch_image: str, instructions: str, 
        quantity: int, output_path: str, log_message: Optional[str], 
        model_is_url: bool, swatch_is_url: bool, timeout_minutes: int,
        cad_design: Optional[str] = None, cad_is_url: bool = False
    ) -> list:
        """Process individual batch items."""
        results = []
        
        for i in range(quantity):
            output_file = self._generate_output_filename(output_path, i + 1)
            result = await self._process_single_item(
                model_image, swatch_image, instructions, output_file, 
                log_message, model_is_url, swatch_is_url, timeout_minutes,
                cad_design, cad_is_url
            )
            results.append(result)
        
        return results
    
    def _generate_output_filename(self, output_path: str, item_number: int) -> str:
        """Generate output filename for specific item number."""
        return output_path.replace('001', f'{item_number:03}')
    
    async def _process_single_item(
        self, model_image: str, swatch_image: str, instructions: str, 
        output_file: str, log_message: Optional[str], 
        model_is_url: bool, swatch_is_url: bool, timeout_minutes: int,
        cad_design: Optional[str] = None, cad_is_url: bool = False
    ) -> Dict[str, Any]:
        """Process a single fabric fusion item."""
        start_time = time.time()
        
        try:
            result = await self._execute_item_processing(
                model_image, swatch_image, instructions, output_file, 
                log_message, model_is_url, swatch_is_url, timeout_minutes,
                cad_design, cad_is_url
            )
        except Exception as e:
            result = self._create_error_result(output_file, str(e))
        
        result['duration_seconds'] = time.time() - start_time
        
        # Add critique score if critique system is available and image was successful
        if result.get('succeeded') and self.critique_system:
            result = await self._add_critique_score(result, model_image, swatch_image, instructions)
        
        return result
    
    async def _execute_item_processing(
        self, model_image: str, swatch_image: str, instructions: str, 
        output_file: str, log_message: Optional[str], 
        model_is_url: bool, swatch_is_url: bool, timeout_minutes: int,
        cad_design: Optional[str] = None, cad_is_url: bool = False
    ) -> Dict[str, Any]:
        """Execute the actual item processing logic."""
        if self._is_fake_image(model_image):
            return self._handle_fake_image(model_image, output_file, log_message)
        
        return await self._process_real_image_with_retries(
            model_image, swatch_image, instructions, output_file, 
            model_is_url, swatch_is_url, timeout_minutes,
            cad_design, cad_is_url
        )
    
    async def _process_real_image_with_retries(
        self, model_image: str, swatch_image: str, instructions: str, 
        output_file: str, model_is_url: bool, swatch_is_url: bool, timeout_minutes: int,
        cad_design: Optional[str] = None, cad_is_url: bool = False
    ) -> Dict[str, Any]:
        """Process real image with direct size validation and resizing."""
        model_dimensions = self.size_validator.get_model_dimensions(model_image, model_is_url)
        
        try:
            result = await self._process_real_image(
                model_image, swatch_image, instructions, output_file, 
                model_is_url, swatch_is_url, timeout_minutes,
                cad_design, cad_is_url
            )
            
            if result.get('succeeded'):
                # Check dimensions but don't fail processing
                generated_dimensions = get_image_dimensions(output_file)
                if generated_dimensions != model_dimensions:
                    self.logger.error(f"\033[91mWarning: Generated image dimensions ({generated_dimensions[0]}x{generated_dimensions[1]}) " + 
                                    f"do not match model image dimensions ({model_dimensions[0]}x{model_dimensions[1]})\033[0m")
                    # Add dimension mismatch info to result but don't fail
                    result['dimension_warning'] = {
                        'expected': model_dimensions,
                        'actual': generated_dimensions
                    }
                return result
            
            return result
            
        except Exception as e:
            return self._create_error_result(output_file, str(e))
    
    def _is_fake_image(self, model_image: str) -> bool:
        """Check if this is a fake image for testing."""
        model_filename = os.path.basename(model_image)
        return model_filename.startswith("fake_")
    
    def _handle_fake_image(self, model_image: str, output_file: str, log_message: Optional[str]) -> Dict[str, Any]:
        """Handle fake image processing for testing."""
        shutil.copy2(model_image, output_file)
        return {
            "output_file": output_file,
            "succeeded": False,  # Mark as 0 for fake images
            "error_message": None,
            "log_message": "'fake_*' image testing protocol applied"
        }
    
    async def _process_real_image(
        self, model_image: str, swatch_image: str, instructions: str, 
        output_file: str, model_is_url: bool, swatch_is_url: bool, timeout_minutes: int,
        cad_design: Optional[str] = None, cad_is_url: bool = False
    ) -> Dict[str, Any]:
        """Process real image using configured provider."""
        try:
            garment_type = self._extract_garment_type(instructions)
            output_image_url = await self._generate_merged_image(
                model_image, swatch_image, instructions, garment_type, 
                model_is_url, swatch_is_url, timeout_minutes,
                cad_design, cad_is_url
            )
            
            await self._download_image(output_image_url, output_file)
            
            return {
                "output_file": output_file,
                "succeeded": True,
                "error_message": None
            }
            
        except Exception as api_error:
            return self._create_api_error_result(output_file, api_error)
    
    async def _generate_merged_image(
        self, model_image: str, swatch_image: str, instructions: str, 
        garment_type: str, model_is_url: bool, swatch_is_url: bool, timeout_minutes: int,
        cad_design: Optional[str] = None, cad_is_url: bool = False
    ) -> str:
        """Generate merged image using configured provider."""
        if self.image_provider == "gemini":
            # Get model dimensions to pass to Gemini API
            model_dimensions = self.size_validator.get_model_dimensions(model_image, model_is_url)
            
            # Load CAD design if provided
            if cad_design:
                from .image_processing_helper_util import _load_image_bytes_and_mime
                # Always load the bytes and MIME type, whether it's a URL or local file
                cad_bytes, cad_mime = _load_image_bytes_and_mime(cad_design)
            else:
                cad_bytes, cad_mime = None, None
            
            return await call_gemini_api(
                model_image=model_image,
                swatch_image=swatch_image,
                instructions=instructions,
                timeout_minutes=timeout_minutes,
                gemini_api_key=self.gemini_api_key,
                gemini_image_model=self.gemini_image_model,
                logger=self.logger,
                model_dimensions=model_dimensions,
                cad_design=cad_bytes,
                cad_mime=cad_mime
            )
        else:
            return await self._call_segmind_api(
                model_image, swatch_image, garment_type, timeout_minutes
            )
    
    async def _add_critique_score(self, result: Dict[str, Any], model_image: str, 
                                 swatch_image: str, instructions: str) -> Dict[str, Any]:
        """Add critique score to the result if critique system is available."""
        if not self._validate_dimensions_before_critique(result['output_file'], model_image):
            return self._handle_critique_validation_failure(result, result['output_file'])
        
        return await self._perform_critique_analysis(result, model_image, swatch_image, instructions)
    
    def _validate_dimensions_before_critique(self, generated_image_path: str, model_image: str) -> bool:
        """Validate image dimensions before proceeding with critique."""
        # Skip dimension validation - accept any size for critique
        return True
    
    def _handle_critique_validation_failure(self, result: Dict[str, Any], output_file: str) -> Dict[str, Any]:
        """Handle critique validation failure."""
        self.logger.error(f"Image dimensions validation failed before critique for {output_file}")
        result['critique_score'] = None
        result['critique_reasoning'] = "Critique skipped due to image size validation failure"
        return result
    
    async def _perform_critique_analysis(self, result: Dict[str, Any], model_image: str, 
                                       swatch_image: str, instructions: str) -> Dict[str, Any]:
        """Perform the actual critique analysis."""
        try:
            critique_response = await self.critique_system.critique_generated_image(
                result['output_file'], instructions, model_image, swatch_image
            )
            if critique_response and hasattr(critique_response, 'score'):
                result['critique_score'] = critique_response.score
                result['critique_reasoning'] = critique_response.reasoning
                result['critique_aspects'] = critique_response.quality_aspects
            else:
                self.logger.warning("Critique response was None or invalid")
                result['critique_score'] = None
                result['critique_reasoning'] = "Critique service returned invalid response"
        except Exception as e:
            # Log full exception details including traceback for debugging
            import traceback
            error_type = type(e).__name__
            error_msg = str(e)
            error_traceback = traceback.format_exc()
            
            # Check for specific connection-related errors
            error_str = error_msg.lower()
            if 'connection' in error_str or 'connect' in error_str or 'name or service not known' in error_str:
                self.logger.warning(
                    f"Critique service connection error (non-blocking): {error_type}: {error_msg}\n"
                    f"Full traceback:\n{error_traceback}"
                )
                result['critique_score'] = None
                result['critique_reasoning'] = f"Critique service unavailable (connection error: {error_type})"
            else:
                self.logger.warning(
                    f"Failed to add critique score (non-blocking): {error_type}: {error_msg}\n"
                    f"Full traceback:\n{error_traceback}"
                )
                result['critique_score'] = None
                # Truncate long error messages for storage
                display_error = error_msg
                if len(display_error) > 200:
                    display_error = display_error[:200] + "..."
                result['critique_reasoning'] = f"Critique failed ({error_type}): {display_error}"
        
        return result
    
    def _create_api_error_result(self, output_file: str, api_error: Exception) -> Dict[str, Any]:
        """Create result for API error."""
        provider_name = "Gemini" if self.image_provider == "gemini" else "Segmind"
        error_message = f"{provider_name} API error: {str(api_error)}"
        
        return {
            "output_file": output_file,
            "succeeded": False,
            "error_message": error_message
        }
    
    def _create_error_result(self, output_file: str, error_message: str) -> Dict[str, Any]:
        """Create result for general error."""
        return {
            "output_file": output_file,
            "succeeded": False,
            "error_message": error_message
        }
    
    def _create_batch_result(
        self, batch_id: str, batch_start_time: str, model_image: str, 
        swatch_image: str, instructions: str, quantity: int, 
        results: list, log_message: Optional[str], cad_design: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create final batch result dictionary."""
        result = {
            "batch_id": batch_id,
            "batch_start_time": batch_start_time,
            "model_image": model_image,  # Keep for backward compatibility
            "swatch_image": swatch_image,  # Keep for backward compatibility
            "model": {"url": model_image, "name": os.path.basename(model_image)},
            "swatch": {"url": swatch_image, "name": os.path.basename(swatch_image)},
            "instructions": instructions,
            "quantity": quantity,
            "results": results,
            "log_message": log_message
        }
        if cad_design:
            result["cad_design"] = {"url": cad_design, "name": os.path.basename(cad_design)}
        return result
    
    def predict_processing_time(self, quantity: int, historical_timings: list) -> int:
        """Wrapper for the simplified_dm function."""
        return predict_processing_time(quantity, historical_timings) 


    
    def _create_size_validation_error_result(self, output_file: str, expected_dimensions: tuple) -> Dict[str, Any]:
        """Create result for size validation failure."""
        actual_dimensions = self._get_actual_dimensions_if_exists(output_file)
        error_message = self.size_validator.create_size_validation_error_message(
            expected_dimensions, actual_dimensions
        )
        
        result = self._create_base_size_validation_result(
            output_file, expected_dimensions, actual_dimensions, error_message
        )
        
        self._add_critique_for_size_failure(result, expected_dimensions, actual_dimensions)
        
        return result
    
    def _get_actual_dimensions_if_exists(self, output_file: str) -> Optional[tuple]:
        """Get actual dimensions if file exists."""
        if not os.path.exists(output_file):
            return None
        
        try:
            return get_image_dimensions(output_file)
        except:
            return None
    
    def _create_base_size_validation_result(self, output_file: str, expected_dimensions: tuple, 
                                          actual_dimensions: Optional[tuple], 
                                          error_message: str) -> Dict[str, Any]:
        """Create base result for size validation failure."""
        return {
            "output_file": output_file,
            "succeeded": False,
            "error_message": error_message,
            "expected_dimensions": expected_dimensions,
            "actual_dimensions": actual_dimensions
        }
    
    def _add_critique_for_size_failure(self, result: Dict[str, Any], expected_dimensions: tuple, 
                                      actual_dimensions: Optional[tuple]) -> None:
        """Add critique response for size validation failure."""
        if not self.critique_system or not actual_dimensions:
            return
        
        try:
            critique_response = self.critique_system.create_size_validation_failure_response(
                expected_dimensions, actual_dimensions
            )
            result['critique_score'] = critique_response.score
            result['critique_reasoning'] = critique_response.reasoning
            result['critique_aspects'] = critique_response.quality_aspects
        except Exception as e:
            self.logger.warning(f"Failed to create size validation critique: {str(e)}") 