"""
Test batch creation with image dimension validation.
"""

import pytest
import tempfile
import os
import shutil
from pathlib import Path
from PIL import Image
from unittest.mock import Mock, patch
from src.web.batch_manager import BatchManager
from src.config import get_config


class TestBatchCreationValidation:
    """Test that batch creation properly validates image dimensions."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.config = get_config()
        
        # Create temporary directories
        self.temp_dir = tempfile.mkdtemp()
        self.upload_dir = os.path.join(self.temp_dir, 'uploads')
        self.output_dir = os.path.join(self.temp_dir, 'output')
        os.makedirs(self.upload_dir, exist_ok=True)
        os.makedirs(self.output_dir, exist_ok=True)
        
        # Mock dependencies
        self.mock_logger = Mock()
        self.mock_cli_service = Mock()
        self.mock_dashboard_storage = Mock()
        
        # Create batch manager with mocked dependencies
        self.batch_manager = BatchManager(
            logger=self.mock_logger,
            cli_service=self.mock_cli_service,
            dashboard_storage=self.mock_dashboard_storage
        )
    
    def teardown_method(self):
        """Clean up test fixtures."""
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def create_test_image(self, width: int, height: int, filename: str) -> str:
        """Create a test image with specified dimensions."""
        filepath = os.path.join(self.upload_dir, filename)
        img = Image.new('RGB', (width, height), color='red')
        img.save(filepath)
        return filepath
    
    @patch('src.config.get_config')
    def test_create_batch_with_valid_images(self, mock_get_config):
        """Test batch creation with images within size limits."""
        # Mock config to return our test directories
        mock_config = Mock()
        mock_config.UPLOAD_FOLDER = self.upload_dir
        mock_config.MODEL_MAX_WIDTH_PIXELS = 1440
        mock_config.MODEL_MAX_HEIGHT_PIXELS = 1440
        mock_config.SWATCH_MAX_WIDTH_PIXELS = 1440
        mock_config.SWATCH_MAX_HEIGHT_PIXELS = 1440
        mock_get_config.return_value = mock_config
        
        # Create test images within limits
        self.create_test_image(800, 600, 'model.jpg')
        self.create_test_image(1000, 1000, 'swatch.jpg')
        
        # Mock dashboard storage
        self.mock_dashboard_storage.create_job.return_value = {'id': 'test-batch-id'}
        
        # Should not raise an exception
        batch_id = self.batch_manager.create_batch(
            name="Test Batch",
            model_image="model.jpg",
            swatch_image="swatch.jpg",
            instructions="Test instructions",
            quantity=3,
            user_email="test@example.com"
        )
        
        assert batch_id is not None
        self.mock_dashboard_storage.create_job.assert_called_once()
    
    @patch('src.config.get_config')
    def test_create_batch_with_oversized_model(self, mock_get_config):
        """Test batch creation with oversized model image."""
        # Mock config to return our test directories
        mock_config = Mock()
        mock_config.UPLOAD_FOLDER = self.upload_dir
        mock_config.MODEL_MAX_WIDTH_PIXELS = 1440
        mock_config.MODEL_MAX_HEIGHT_PIXELS = 1440
        mock_config.SWATCH_MAX_WIDTH_PIXELS = 1440
        mock_config.SWATCH_MAX_HEIGHT_PIXELS = 1440
        mock_get_config.return_value = mock_config
        
        # Create oversized model image
        self.create_test_image(2000, 1500, 'model.jpg')
        self.create_test_image(1000, 1000, 'swatch.jpg')
        
        # Should raise an exception
        with pytest.raises(Exception) as exc_info:
            self.batch_manager.create_batch(
                name="Test Batch",
                model_image="model.jpg",
                swatch_image="swatch.jpg",
                instructions="Test instructions",
                quantity=3,
                user_email="test@example.com"
            )
        
        error_msg = str(exc_info.value)
        assert "Model image dimensions" in error_msg
        assert "2000x1500 pixels" in error_msg
        assert "1440x1440 pixels" in error_msg
    
    @patch('src.config.get_config')
    def test_create_batch_with_oversized_swatch(self, mock_get_config):
        """Test batch creation with oversized swatch image."""
        # Mock config to return our test directories
        mock_config = Mock()
        mock_config.UPLOAD_FOLDER = self.upload_dir
        mock_config.MODEL_MAX_WIDTH_PIXELS = 1440
        mock_config.MODEL_MAX_HEIGHT_PIXELS = 1440
        mock_config.SWATCH_MAX_WIDTH_PIXELS = 1440
        mock_config.SWATCH_MAX_HEIGHT_PIXELS = 1440
        mock_get_config.return_value = mock_config
        
        # Create valid model but oversized swatch
        self.create_test_image(800, 600, 'model.jpg')
        self.create_test_image(1500, 2000, 'swatch.jpg')
        
        # Should raise an exception
        with pytest.raises(Exception) as exc_info:
            self.batch_manager.create_batch(
                name="Test Batch",
                model_image="model.jpg",
                swatch_image="swatch.jpg",
                instructions="Test instructions",
                quantity=3,
                user_email="test@example.com"
            )
        
        error_msg = str(exc_info.value)
        assert "Swatch image dimensions" in error_msg
        assert "1500x2000 pixels" in error_msg
        assert "1440x1440 pixels" in error_msg
    
    @patch('src.config.get_config')
    def test_create_batch_with_both_oversized_images(self, mock_get_config):
        """Test batch creation with both images oversized."""
        # Mock config to return our test directories
        mock_config = Mock()
        mock_config.UPLOAD_FOLDER = self.upload_dir
        mock_config.MODEL_MAX_WIDTH_PIXELS = 1440
        mock_config.MODEL_MAX_HEIGHT_PIXELS = 1440
        mock_config.SWATCH_MAX_WIDTH_PIXELS = 1440
        mock_config.SWATCH_MAX_HEIGHT_PIXELS = 1440
        mock_get_config.return_value = mock_config
        
        # Create oversized images
        self.create_test_image(2000, 2000, 'model.jpg')
        self.create_test_image(1800, 1600, 'swatch.jpg')
        
        # Should raise an exception (model validation happens first)
        with pytest.raises(Exception) as exc_info:
            self.batch_manager.create_batch(
                name="Test Batch",
                model_image="model.jpg",
                swatch_image="swatch.jpg",
                instructions="Test instructions",
                quantity=3,
                user_email="test@example.com"
            )
        
        error_msg = str(exc_info.value)
        assert "Model image dimensions" in error_msg
        assert "2000x2000 pixels" in error_msg 