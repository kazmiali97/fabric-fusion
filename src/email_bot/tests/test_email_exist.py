import pytest
import requests
from totodev.app_config_root_class import AppConfigRootClass

CONFIG = AppConfigRootClass.dynaload_app_config(__file__, require_config_file=True)

def test_email_exists():
        """test if email exists or not"""

        url = f"""https://login.microsoftonline.com/{CONFIG["TENNANT_ID"]}/oauth2/v2.0/token"""
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        data = {
            'grant_type': 'client_credentials',
            'client_id': CONFIG["MICROSOFT_APP_ID"],
            'client_secret': CONFIG['MICROSOFT_APP_PASSWORD'],
            'scope': 'https://graph.microsoft.com/.default'
        }

        response = requests.post(url, headers=headers, data=data)
        access_token = response.json()['access_token']

        graph_endpoint =f'https://graph.microsoft.com/v1.0/users/{CONFIG["EMAIL_BOT_ADDRESS"]}'

        headers = {
            'Authorization': 'Bearer ' + access_token,
            'Accept': 'application/json'
        }

        response = requests.get(graph_endpoint, headers=headers)
        user_data = response.json()

        email=user_data.get('mail')

        assert email==CONFIG["EMAIL_BOT_ADDRESS"]

                
        