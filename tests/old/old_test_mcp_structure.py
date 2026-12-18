"""
Test the MCP server structure and basic functionality.
"""

import pytest
import tempfile
import os
from pathlib import Path

from src.core.database import SwatchLogger
from src.core.image_processing import ImageProcessor


class TestMCPStructure:
    """Test the MCP server structure and basic functionality."""
    
    def test_database_logger_initialization(self):
        """Test that the database logger can be initialized."""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Set LOG_DIR environment variable for testing
            os.environ['LOG_DIR'] = temp_dir
            
            logger = SwatchLogger()
            assert logger is not None
            assert logger.db_path.exists()
            
            # Clean up
            logger.close()
    
    def test_image_processor_initialization(self):
        """Test that the image processor can be initialized."""
        processor = ImageProcessor()
        assert processor is not None
    
    def test_predict_processing_time(self):
        """Test the processing time prediction functionality."""
        processor = ImageProcessor()
        
        # Test with no historical data
        predicted = processor.predict_processing_time(5, [])
        assert predicted == 15  # 5 * 3 seconds
        
        # Test with historical data
        historical_timings = [1.0, 2.0, 3.0, 4.0, 5.0]
        predicted = processor.predict_processing_time(3, historical_timings)
        assert predicted > 0  # Should be positive
        
        # Test with single timing
        predicted = processor.predict_processing_time(2, [1.5])
        assert predicted > 0 