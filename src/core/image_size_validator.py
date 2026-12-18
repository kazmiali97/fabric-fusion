"""
Image size validation functionality for fabric fusion operations.
"""

import os
import logging
from typing import Tuple, Optional
from .image_processing_helper_util import get_image_dimensions
from PIL import Image

class ImageSizeValidator:
    """Handles image size validation operations."""
    
    def __init__(self, logger: logging.Logger = None, auto_resize: bool = True):
        """Initialize the size validator."""
        self.logger = logger or logging.getLogger(__name__)
        self.auto_resize = auto_resize
    
    def get_model_dimensions(self, model_image: str, model_is_url: bool) -> Tuple[int, int]:
        """Get dimensions of the model image."""
        if model_is_url:
            return self._get_url_image_dimensions(model_image)
        return get_image_dimensions(model_image)
    
    def _get_url_image_dimensions(self, model_image: str) -> Tuple[int, int]:
        """Get dimensions from URL image."""
        import tempfile
        import requests
        
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            response = requests.get(model_image, verify=False)
            response.raise_for_status()
            tmp_file.write(response.content)
            tmp_path = tmp_file.name
        
        try:
            dimensions = get_image_dimensions(tmp_path)
        finally:
            os.unlink(tmp_path)
        return dimensions
    
    def validate_and_resize_image(self, generated_image_path: str, expected_dimensions: Tuple[int, int]) -> bool:
        """Validate image dimensions and resize if necessary."""
        try:
            actual_dimensions = get_image_dimensions(generated_image_path)
            
            if actual_dimensions == expected_dimensions:
                return True
            
            if not self.auto_resize:
                self.logger.warning(f"Size mismatch and auto-resize disabled: expected {expected_dimensions}, got {actual_dimensions}")
                return False
            
            # Resize the image to match expected dimensions
            self._resize_image_to_dimensions(generated_image_path, expected_dimensions)
            self.logger.info(f"Resized image from {actual_dimensions} to {expected_dimensions}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to validate/resize image: {str(e)}")
            return False
    
    def _resize_image_to_dimensions(self, image_path: str, target_dimensions: Tuple[int, int]) -> None:
        """Resize image to target dimensions using PIL."""
        try:
            
            
            with Image.open(image_path) as img:
                # Convert to RGB if necessary
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Resize image
                resized_img = img.resize(target_dimensions, Image.Resampling.LANCZOS)
                
                # Save back to the same file
                resized_img.save(image_path, quality=95, optimize=True)
                
        except ImportError:
            raise Exception("PIL/Pillow is required for image resizing")
        except Exception as e:
            raise Exception(f"Failed to resize image: {str(e)}")
    
    def validate_generated_image_size(self, generated_image_path: str, expected_dimensions: Tuple[int, int]) -> bool:
        """Validate that generated image matches expected dimensions (with auto-resize)."""
        return self.validate_and_resize_image(generated_image_path, expected_dimensions)
    
    def validate_dimensions_before_critique(self, generated_image_path: str, model_image: str) -> bool:
        """Validate image dimensions before proceeding with critique."""
        if not os.path.exists(model_image):
            return True
        
        try:
            model_dimensions = get_image_dimensions(model_image)
            generated_dimensions = get_image_dimensions(generated_image_path)
            return model_dimensions == generated_dimensions
        except Exception as e:
            self.logger.warning(f"Could not validate dimensions before critique: {str(e)}")
            return True
    
    def cleanup_incorrect_image(self, image_path: str) -> None:
        """Remove incorrectly sized image file."""
        if os.path.exists(image_path):
            os.remove(image_path)
    
    def create_size_validation_error_message(self, expected_dimensions: Tuple[int, int], 
                                           actual_dimensions: Optional[Tuple[int, int]]) -> str:
        """Create error message for size validation failure."""
        message = "\033[91m"  # Start red color
        message += f"Generated image size validation failed!\n"
        message += f"Expected dimensions: {expected_dimensions[0]}x{expected_dimensions[1]} pixels\n"
        
        if actual_dimensions:
            message += f"Actual dimensions: {actual_dimensions[0]}x{actual_dimensions[1]} pixels\n"
        
        message += "The AI image generation service produced an image with different dimensions than the model image."
        message += "\033[0m"  # Reset color
        return message
