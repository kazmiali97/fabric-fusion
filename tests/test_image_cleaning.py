"""
Test image cleaning functionality for API compatibility.
"""

import pytest
import tempfile
import os
from PIL import Image
from src.core.image_processing import ImageProcessor


class TestImageCleaning:
    """Test that image cleaning removes metadata and ensures API compatibility."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.image_processor = ImageProcessor()
    
    def create_test_image_with_metadata(self, width: int, height: int, filename: str) -> str:
        """Create a test image with metadata."""
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            # Create a simple test image
            img = Image.new('RGB', (width, height), color='red')
            
            # Add some metadata
            img.info['exif'] = b'fake_exif_data'
            img.info['photoshop'] = b'fake_photoshop_data'
            img.info['dpi'] = (300.0, 300.0)
            
            img.save(tmp_file.name, format='JPEG', quality=95)
            return tmp_file.name
    
    def test_image_cleaning_removes_metadata(self):
        """Test that image cleaning removes metadata."""
        # Create test image with metadata
        test_image_path = self.create_test_image_with_metadata(800, 600, 'test.jpg')
        
        try:
            # Get the cleaned base64 data
            base64_data = self.image_processor._image_to_base64_url(test_image_path)
            
            # Verify it's a valid data URL
            assert base64_data.startswith('data:image/jpeg;base64,')
            
            # Decode and verify the cleaned image
            import base64
            import io
            
            # Extract the base64 part
            base64_part = base64_data.split(',')[1]
            image_data = base64.b64decode(base64_part)
            
            # Open the cleaned image
            cleaned_img = Image.open(io.BytesIO(image_data))
            
            # Verify it's in the correct format
            assert cleaned_img.format == 'JPEG'
            assert cleaned_img.mode == 'RGB'
            assert cleaned_img.size == (800, 600)
            
            # Verify metadata is removed (info should be minimal)
            assert 'exif' not in cleaned_img.info
            assert 'photoshop' not in cleaned_img.info
            assert 'dpi' not in cleaned_img.info
            
        finally:
            os.unlink(test_image_path)
    
    def test_image_cleaning_converts_formats(self):
        """Test that image cleaning converts different formats to JPEG."""
        # Create a PNG image
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
            img = Image.new('RGBA', (400, 300), color=(255, 0, 0, 128))  # RGBA with alpha
            img.save(tmp_file.name, format='PNG')
            test_image_path = tmp_file.name
        
        try:
            # Get the cleaned base64 data
            base64_data = self.image_processor._image_to_base64_url(test_image_path)
            
            # Verify it's converted to JPEG
            assert base64_data.startswith('data:image/jpeg;base64,')
            
            # Decode and verify
            import base64
            import io
            
            base64_part = base64_data.split(',')[1]
            image_data = base64.b64decode(base64_part)
            cleaned_img = Image.open(io.BytesIO(image_data))
            
            # Should be converted to RGB (no alpha channel)
            assert cleaned_img.mode == 'RGB'
            assert cleaned_img.format == 'JPEG'
            
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_for_api_valid_image(self):
        """Test API validation with valid image."""
        # Create a valid test image
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            img = Image.new('RGB', (800, 600), color='red')
            img.save(tmp_file.name, format='JPEG')
            test_image_path = tmp_file.name
        
        try:
            # Should not raise an exception
            self.image_processor.validate_image_for_api(test_image_path, "test")
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_for_api_unsupported_format(self):
        """Test API validation with unsupported format."""
        # Create a BMP image (unsupported)
        with tempfile.NamedTemporaryFile(suffix='.bmp', delete=False) as tmp_file:
            img = Image.new('RGB', (800, 600), color='red')
            img.save(tmp_file.name, format='BMP')
            test_image_path = tmp_file.name
        
        try:
            with pytest.raises(Exception) as exc_info:
                self.image_processor.validate_image_for_api(test_image_path, "test")
            
            error_msg = str(exc_info.value)
            assert "not supported" in error_msg
            assert "BMP" in error_msg
        finally:
            os.unlink(test_image_path)
    
    def test_validate_image_for_api_too_small(self):
        """Test API validation with too small image."""
        # Create a small test image
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            img = Image.new('RGB', (32, 32), color='red')  # Too small
            img.save(tmp_file.name, format='JPEG')
            test_image_path = tmp_file.name
        
        try:
            with pytest.raises(Exception) as exc_info:
                self.image_processor.validate_image_for_api(test_image_path, "test")
            
            error_msg = str(exc_info.value)
            assert "too small" in error_msg
            assert "32x32" in error_msg
        finally:
            os.unlink(test_image_path) 