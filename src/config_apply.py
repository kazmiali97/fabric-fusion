import os
from typing import Callable
from pathlib import Path

from totodev.app_config_root_class import AppConfigRootClass
from totodev.llm.simplified_llm import SimplifiedLLM
from totodev.pipes.toto_pipe_factory import ToToPipeFactory


CONFIG:AppConfigRootClass = AppConfigRootClass.dynaload(__file__)
# Because of contents of config.py, above line creates volatile subdirectories


### LLM REGISTRATION BELOW
#
# Attempt to register all LLM_<name>_PKD entries in the config
for llm_cfg_key in (k for k in CONFIG.keys() if k.startswith("LLM_") and k.endswith("_PKD")):
    SimplifiedLLM.register_maker_by_pkd(llm_cfg_key, CONFIG[llm_cfg_key])

# Register DEFAULT/CHEAP aliases only if LLM_O4_AZURE_PKD was registered (e.g. set in env for OS mode)
_available = SimplifiedLLM.available_llm_configs()
if "LLM_O4_AZURE_PKD" in _available:
    SimplifiedLLM.register_maker_alias("LLM_O4_AZURE_PKD", "DEFAULT")
    SimplifiedLLM.register_maker_alias("LLM_O4_AZURE_PKD", "CHEAP")
#
### LLM REGISTRATION ABOVE


# # Register Langfuse project (for prompt refreshing)
# SimpleLLMPrompt.register_langfuse_creds(host=CONFIG['LANGFUSE_PROJECT_PKD']['Host'],
#                                         public_key=CONFIG['LANGFUSE_PROJECT_PKD']['PublicKey'],
#                                         secret_key=CONFIG['LANGFUSE_PROJECT_PKD']['SecretKey']
#                                        )

# Define a global Folder Factory that will be used to create folders for all pipes
PIPE_FACTORY:ToToPipeFactory = ToToPipeFactory(pipe_tree_root = CONFIG['PROJ_DIRS']['pipes_working'] ,
                                 config_obj = CONFIG,
                                 retain_days = 7,
                                 monitor_days = 2
                                 )
