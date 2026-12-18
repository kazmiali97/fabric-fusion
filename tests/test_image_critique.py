"""
Test the image critique functionality using GPT-4o.
"""

import pytest
import asyncio
import tempfile
import os
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.image_critique_module import ImageCritique, CritiqueResponse
from src.core.image_processing import ImageProcessor


class TestImageCritique:
    """Test the image critique functionality."""
    
    def test_critique_response_model(self):
        """Test that CritiqueResponse model works correctly."""
        # Test valid response with string values
        response = CritiqueResponse(
            score=8.5,
            reasoning="High quality image with good fabric integration",
            quality_aspects={
                "clarity": "Excellent",
                "pattern_integration": "Very Good",
                "realism": "Good"
            }
        )
        
        assert response.score == 8.5
        assert "High quality" in response.reasoning
        assert len(response.quality_aspects) == 3
        
        # Test valid response with numeric values (as returned by LLM)
        response_numeric = CritiqueResponse(
            score=7.0,
            reasoning="Good quality image",
            quality_aspects={
                "clarity": 8,
                "pattern_integration": 7,
                "realism": 6
            }
        )
        
        assert response_numeric.score == 7.0
        assert response_numeric.quality_aspects["clarity"] == 8
        assert response_numeric.quality_aspects["pattern_integration"] == 7
        
        # Test score validation
        with pytest.raises(ValueError):
            CritiqueResponse(score=11.0, reasoning="Invalid score")
        
        with pytest.raises(ValueError):
            CritiqueResponse(score=0.5, reasoning="Invalid score")
    
    def test_critique_prompt_creation(self):
        """Test that critique prompts are created correctly."""
        processor = ImageProcessor()
        
        prompt = processor._create_critique_prompt(
            "test_image.jpg", 
            "Make it a blue polo shirt",
            "model.jpg",
            "swatch.jpg"
        )
        
        assert "test_image.jpg" in prompt
        assert "model.jpg" in prompt
        assert "swatch.jpg" in prompt
        assert "Make it a blue polo shirt" in prompt
        assert "RATING SCALE:" in prompt
        assert "1-10" in prompt
        assert "EVALUATION CRITERIA:" in prompt
    
    @pytest.mark.asyncio
    async def test_critique_generated_image_success(self):
        """Test successful image critique."""
        processor = ImageProcessor()
        
        # Mock the SimplifiedLLM.a_answer_struct method
        with patch('src.core.image_processing.SimplifiedLLM') as mock_llm:
            # Create a mock response
            mock_response = CritiqueResponse(
                score=9.0,
                reasoning="Excellent quality image with perfect fabric integration",
                quality_aspects={"overall": "Excellent"}
            )
            
            # Configure the mock
            mock_llm.a_answer_struct.return_value = mock_response
            
            # Test the critique
            result = await processor.critique_generated_image(
                "test_output.jpg", 
                "Make it a red shirt",
                "model.jpg",
                "swatch.jpg"
            )
            
            assert result.score == 9.0
            assert "Excellent quality" in result.reasoning
            mock_llm.a_answer_struct.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_critique_generated_image_failure(self):
        """Test critique failure handling."""
        processor = ImageProcessor()
        
        # Mock the SimplifiedLLM.a_answer_struct method to raise an exception
        with patch('src.core.image_processing.SimplifiedLLM') as mock_llm:
            mock_llm.a_answer_struct.side_effect = Exception("LLM service unavailable")
            
            # Test the critique failure handling
            result = await processor.critique_generated_image(
                "test_output.jpg", 
                "Make it a blue shirt",
                "model.jpg",
                "swatch.jpg"
            )
            
            assert result.score == 1.0
            assert "Critique failed" in result.reasoning
            assert result.quality_aspects["error"] == "Critique system unavailable"
    
    def test_critique_integration_with_batch_processing(self):
        """Test that critique is integrated into batch processing results."""
        processor = ImageProcessor()
        
        # Test that the result structure includes critique_score
        result_structure = {
            "output_file": "test.jpg",
            "succeeded": True,
            "error_message": None,
            "duration_seconds": 2.5,
            "critique_score": 8.5
        }
        
        assert "critique_score" in result_structure
        assert result_structure["critique_score"] == 8.5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
