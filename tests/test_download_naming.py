"""
Test the new download naming pattern for images.
"""

import pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import json


def test_download_naming_pattern():
    """Test that the new naming pattern is correctly formatted."""
    
    # Mock job data
    job_data = {
        'id': 'test_batch_123',
        'name': 'Summer Collection Test',
        'created_at': '2025-01-15T10:30:00.000Z',
        'generated_images': [
            {
                'id': 'img_test_batch_123_0',
                'url': '/output/result_001.jpg',
                'path': '/path/to/result_001.jpg',
                'is_favorite': False
            },
            {
                'id': 'img_test_batch_123_1', 
                'url': '/output/result_002.png',
                'path': '/path/to/result_002.png',
                'is_favorite': True
            }
        ]
    }
    
    # Test the naming pattern logic
    from datetime import datetime
    
    # Format the generation date
    created_date = datetime.fromisoformat(job_data['created_at'].replace('Z', '+00:00'))
    generation_date = created_date.strftime('%Y-%m-%d')
    
    # Create batch name
    batch_name = job_data['name'].replace(' ', '_')
    
    # Test first image (index 0 -> ref_num 01)
    image1 = job_data['generated_images'][0]
    index_part = image1['id'].split('_')[-1]
    ref_num = int(index_part) + 1
    file_extension = Path(image1['url'].split('/')[-1]).suffix.lstrip('.')
    
    expected_name1 = f"{generation_date}_{batch_name}_merged_{ref_num:02d}.{file_extension}"
    assert expected_name1 == "2025-01-15_Summer_Collection_Test_merged_01.jpg"
    
    # Test second image (index 1 -> ref_num 02)
    image2 = job_data['generated_images'][1]
    index_part = image2['id'].split('_')[-1]
    ref_num = int(index_part) + 1
    file_extension = Path(image2['url'].split('/')[-1]).suffix.lstrip('.')
    
    expected_name2 = f"{generation_date}_{batch_name}_merged_{ref_num:02d}.{file_extension}"
    assert expected_name2 == "2025-01-15_Summer_Collection_Test_merged_02.png"


def test_zip_filename_pattern():
    """Test that zip file names follow the correct pattern."""
    
    # Test favorites zip filename
    batch_id = 'test_batch_123'
    generation_date = '2025-01-15'
    batch_name = 'Summer_Collection_Test'
    
    favorites_zip_name = f"{generation_date}_{batch_name}_favorite_{batch_id}.zip"
    assert favorites_zip_name == "2025-01-15_Summer_Collection_Test_favorite_test_batch_123.zip"
    
    # Test all images zip filename
    all_zip_name = f"{generation_date}_{batch_name}_all_{batch_id}.zip"
    assert all_zip_name == "2025-01-15_Summer_Collection_Test_all_test_batch_123.zip"


def test_reference_number_extraction():
    """Test that reference numbers are correctly extracted from image IDs."""
    
    # Test valid image ID
    image_id = "img_test_batch_123_5"
    index_part = image_id.split('_')[-1]
    ref_num = int(index_part) + 1
    assert ref_num == 6
    
    # Test edge case with invalid ID
    image_id = "img_test_batch_123_invalid"
    try:
        index_part = image_id.split('_')[-1]
        ref_num = int(index_part) + 1
        assert False, "Should have raised ValueError"
    except ValueError:
        # Expected behavior
        pass


if __name__ == "__main__":
    pytest.main([__file__]) 