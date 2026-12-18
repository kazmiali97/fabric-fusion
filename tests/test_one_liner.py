"""
Test the one-liner functionality with test images.
"""

import pytest
import asyncio
import tempfile
import os
import shutil
from pathlib import Path

# Add the src directory to the Python path
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from src.core.image_processing import ImageProcessor
from src.core.database import SwatchLogger


class TestOneLinerFunctionality:
    """Test that the one-liner functionality works correctly."""
    
    def test_generate_with_test_images(self):
        """Test generating images using the test images."""
        async def run_test():
            # Set up test environment
            with tempfile.TemporaryDirectory() as temp_dir:
                os.environ['LOG_DIR'] = temp_dir
                
                # Initialize components
                processor = ImageProcessor()
                logger = SwatchLogger()
                
                try:
                    # Test image paths
                    model_image = "tests/test_images/fake_model.jpg"
                    swatch_image = "tests/test_images/swatch.jpg"
                    output_path = os.path.join(temp_dir, "result_001.jpg")
                    
                    # Verify test images exist
                    assert Path(model_image).exists(), f"Test model image not found: {model_image}"
                    assert Path(swatch_image).exists(), f"Test swatch image not found: {swatch_image}"
                    
                    # Process the batch
                    batch_result = await processor.merge_swatch_batch(
                        model_image=model_image,
                        swatch_image=swatch_image,
                        instructions="Test generation",
                        quantity=2,
                        output_path=output_path
                    )
                    
                    # Verify results
                    assert len(batch_result["results"]) == 2
                    assert batch_result["batch_id"] is not None
                    
                    # Check that output files were created (for fake images)
                    for result in batch_result["results"]:
                        if "fake_" in model_image:
                            # For fake images, files should be copied
                            assert Path(result["output_file"]).exists()
                    
                    print(f"✓ Generated {len(batch_result['results'])} images successfully")
                    
                finally:
                    logger.close()
        
        # Run the async test
        asyncio.run(run_test())
    
    def test_test_images_exist(self):
        """Test that the test images exist in the correct location."""
        test_images_dir = Path("tests/test_images")
        assert test_images_dir.exists(), "tests/test_images directory should exist"
        
        fake_model = test_images_dir / "fake_model.jpg"
        swatch = test_images_dir / "swatch.jpg"
        
        assert fake_model.exists(), "fake_model.jpg should exist in tests/test_images/"
        assert swatch.exists(), "swatch.jpg should exist in tests/test_images/"
        
        print("✓ Test images found in correct location") 