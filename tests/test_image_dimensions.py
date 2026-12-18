"""
Test image dimension validation functionality.
"""

import pytest
import tempfile
import os
from pathlib import Path
from PIL import Image
from src.core.image_processing import ImageProcessor
from src.config import get_config


class TestImageDimensionValidation:
    """Test image dimension validation functionality."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.image_processor = ImageProcessor()
        self.config = get_config()
    
    def create_test_image(self, width: int, height: int, filename: str = "test_image.png") -> str:
        """Create a test image with specified dimensions."""
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
            # Create a simple test image
            img = Image.new('RGB', (width, height), color='red')
            img.save(tmp_file.name)
            return tmp_file.name
    
    def test_get_image_dimensions(self):
        """Test getting image dimensions."""
        # Create a test image
        test_image_path = self.create_test_image(800, 600)
        
        try:
            width, height = self.image_processor.get_image_dimensions(test_image_path)
            assert width == 800
            assert height == 600
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_dimensions_within_limits(self):
        """Test validation when image is within size limits."""
        # Create a test image within limits
        test_image_path = self.create_test_image(1000, 1000)
        
        try:
            # Should not raise an exception
            self.image_processor.validate_image_dimensions(
                test_image_path, 
                self.config.MODEL_MAX_WIDTH_PIXELS, 
                self.config.MODEL_MAX_HEIGHT_PIXELS, 
                "test"
            )
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_dimensions_exceeds_limits(self):
        """Test validation when image exceeds size limits."""
        # Create a test image that exceeds limits
        test_image_path = self.create_test_image(2000, 2000)
        
        try:
            with pytest.raises(Exception) as exc_info:
                self.image_processor.validate_image_dimensions(
                    test_image_path, 
                    self.config.MODEL_MAX_WIDTH_PIXELS, 
                    self.config.MODEL_MAX_HEIGHT_PIXELS, 
                    "test"
                )
            
            # Check that the error message is helpful
            error_msg = str(exc_info.value)
            assert "2000x2000 pixels" in error_msg
            assert "1440x1440 pixels" in error_msg
            assert "Please resize your image" in error_msg
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_dimensions_width_exceeds(self):
        """Test validation when only width exceeds limits."""
        # Create a test image with width exceeding limits
        test_image_path = self.create_test_image(2000, 1000)
        
        try:
            with pytest.raises(Exception) as exc_info:
                self.image_processor.validate_image_dimensions(
                    test_image_path, 
                    self.config.MODEL_MAX_WIDTH_PIXELS, 
                    self.config.MODEL_MAX_HEIGHT_PIXELS, 
                    "test"
                )
            
            error_msg = str(exc_info.value)
            assert "2000x1000 pixels" in error_msg
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_dimensions_height_exceeds(self):
        """Test validation when only height exceeds limits."""
        # Create a test image with height exceeding limits
        test_image_path = self.create_test_image(1000, 2000)
        
        try:
            with pytest.raises(Exception) as exc_info:
                self.image_processor.validate_image_dimensions(
                    test_image_path, 
                    self.config.MODEL_MAX_WIDTH_PIXELS, 
                    self.config.MODEL_MAX_HEIGHT_PIXELS, 
                    "test"
                )
            
            error_msg = str(exc_info.value)
            assert "1000x2000 pixels" in error_msg
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_dimensions_custom_image_type(self):
        """Test validation with custom image type in error message."""
        # Create a test image that exceeds limits
        test_image_path = self.create_test_image(2000, 2000)
        
        try:
            with pytest.raises(Exception) as exc_info:
                self.image_processor.validate_image_dimensions(
                    test_image_path, 
                    self.config.MODEL_MAX_WIDTH_PIXELS, 
                    self.config.MODEL_MAX_HEIGHT_PIXELS, 
                    "model"
                )
            
            error_msg = str(exc_info.value)
            assert "Model image dimensions" in error_msg
        finally:
            os.unlink(test_image_path) 