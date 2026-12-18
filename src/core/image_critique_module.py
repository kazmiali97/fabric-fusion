"""
Image critique functionality using GPT-4o for quality assessment.
"""

import os
import logging
from typing import Dict, Any, Union, Optional
from pydantic import BaseModel, Field
from totodev.llm.simplified_llm import SimplifiedLLM
from totodev.llm.simple_llm_prompt import SimpleLLMPrompt

class CritiqueResponse(BaseModel):
    """Response model for image critique scoring."""
    score: float = Field(..., ge=1.0, le=10.0, description="Image quality score from 1-10")
    reasoning: str = Field(..., description="Detailed explanation for the score")
    quality_aspects: Dict[str, Union[str, int, float]] = Field(default_factory=dict, description="Specific quality aspects and their ratings")


class ImageCritique:
    """Handles image critique functionality using GPT-4o."""
    
    def __init__(self, logger: logging.Logger = None):
        """Initialize the image critique system."""
        self.logger = logger or logging.getLogger(__name__)
        # Load the prompt template
        self.prompt_template = SimpleLLMPrompt.from_file("src/core/prompts/image_critique.yaml")
    
    async def critique_generated_image(self, image_path: str, instructions: str = "", 
                                     model_image_path: Optional[str] = None, 
                                     swatch_image_path: Optional[str] = None) -> Optional[CritiqueResponse]:
        """Use GPT-4o to critique a generated image and assign a quality score from 1-10."""
        try:
            critique_prompt = self._create_critique_prompt(
                image_path, instructions, model_image_path, swatch_image_path
            )
            
            critique_response = await self._get_critique_from_llm(critique_prompt)
            return critique_response
            
        except Exception as e:
            # Log full exception details including traceback for debugging
            import traceback
            error_details = {
                'error_type': type(e).__name__,
                'error_message': str(e),
                'error_args': getattr(e, 'args', None),
                'traceback': traceback.format_exc()
            }
            
            # Check for specific connection-related errors
            error_str = str(e).lower()
            if 'connection' in error_str or 'connect' in error_str or 'name or service not known' in error_str:
                self.logger.warning(
                    f"Critique service connection error (non-blocking): {error_details['error_type']}: {error_details['error_message']}\n"
                    f"Full traceback:\n{error_details['traceback']}"
                )
            else:
                self.logger.warning(
                    f"Error in critique_generated_image (non-blocking): {error_details['error_type']}: {error_details['error_message']}\n"
                    f"Full traceback:\n{error_details['traceback']}"
                )
            return None
    
    async def _get_critique_from_llm(self, critique_prompt: str) -> CritiqueResponse:
        """Get critique response from the LLM."""
        return await SimplifiedLLM.a_answer_struct(
            final_prompt_text=critique_prompt,
            pydantic_data_class=CritiqueResponse,
            config_name="LLM_O4_AZURE_PKD",  # Use the 4o model
            retry_max=2,
            logging_label="image_critique"
        )
    
    def _create_critique_prompt(self, image_path: str, instructions: str, 
                               model_image_path: Optional[str] = None, 
                               swatch_image_path: Optional[str] = None) -> str:
        """Create a detailed prompt for the critique model using the template."""
        context_info = self._extract_context_info(image_path, model_image_path, swatch_image_path, instructions)
        
        # Render the prompt template with the context variables
        rendered_prompts = self.prompt_template.render(**context_info)
        
        # If we have both system and user prompts, combine them
        if isinstance(rendered_prompts, list) and len(rendered_prompts) == 2:
            return f"{rendered_prompts[0]}\n\n{rendered_prompts[1]}"
        else:
            return rendered_prompts
    
    def _extract_context_info(self, image_path: str, model_image_path: Optional[str], 
                             swatch_image_path: Optional[str], instructions: str) -> Dict[str, str]:
        """Extract context information for the critique prompt."""
        return {
            "generated_filename": os.path.basename(image_path),
            "model_filename": os.path.basename(model_image_path) if model_image_path else "Not provided",
            "swatch_filename": os.path.basename(swatch_image_path) if swatch_image_path else "Not provided",
            "instructions": instructions or "No specific instructions provided"
        }

    def create_size_validation_failure_response(self, expected_dimensions: tuple, actual_dimensions: tuple) -> CritiqueResponse:
        """Create a critique response for size validation failures."""
        return CritiqueResponse(
            score=1.0,  # Lowest score for size mismatch
            reasoning=f"Image size validation failed. "
                     f"Expected dimensions: {expected_dimensions[0]}x{expected_dimensions[1]} pixels. "
                     f"Actual dimensions: {actual_dimensions[0]}x{actual_dimensions[1]} pixels. "
                     f"This is a critical failure as the generated image must match the model image dimensions exactly.",
            quality_aspects={
                "size_compliance": "FAILED",
                "expected_width": expected_dimensions[0],
                "expected_height": expected_dimensions[1],
                "actual_width": actual_dimensions[0],
                "actual_height": actual_dimensions[1],
                "overall_quality": "UNACCEPTABLE"
            }
        )
