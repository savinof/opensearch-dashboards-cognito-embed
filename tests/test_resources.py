import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1] / 'src' / 'cfn-custom-resources'
EVENT = {'ResourceProperties': dict.fromkeys(
    'UserPoolId ClientId CloudFrontDistributionUrl OpensearchHeadersHandler'.split(),
    'test'
)}


class ResourceTests(unittest.TestCase):
    def load(self, folder):
        sdk, crhelper = MagicMock(), MagicMock()
        self.api = sdk.client.return_value
        self.helper = crhelper.CfnResource.return_value
        self.helper.create.side_effect = self.helper.update.side_effect = lambda f: f
        with patch.dict(sys.modules, boto3=sdk, crhelper=crhelper):
            return runpy.run_path(str(ROOT / folder / 'lambda.py'))

    def test_errors_reach_crhelper(self):
        for folder, callback, operation in [
            ('cognito-client-retrieval', 'retrieve_cognito_client', 'list_user_pool_clients'),
            ('update-cognito-url', 'update_cognito_url_handler', 'update_user_pool_client'),
            ('publish-opensearch-headers-handler', 'publish_opensearch_headers_handler', 'publish_version'),
        ]:
            with self.subTest(folder=folder):
                handler = self.load(folder)[callback]
                getattr(self.api, operation).side_effect = RuntimeError('AWS error')
                with self.assertRaisesRegex(RuntimeError, 'AWS error'):
                    handler(EVENT, None)

    def test_client_selection(self):
        handler = self.load('cognito-client-retrieval')['retrieve_cognito_client']
        pages = self.api.list_user_pool_clients
        match = {'ClientName': 'AmazonOpenSearchService-demo', 'ClientId': 'id'}
        for clients in [[], [match, match]]:
            pages.side_effect = [{'UserPoolClients': clients}]
            with self.assertRaises(ValueError):
                handler(EVENT, None)
        self.api.describe_user_pool_client.assert_not_called()
        pages.side_effect = [{'UserPoolClients': [], 'NextToken': 'next'}, {'UserPoolClients': [match]}]
        self.api.describe_user_pool_client.return_value = {'UserPoolClient': {'ClientSecret': 'test'}}
        handler(EVENT, None)
        pages.assert_called_with(UserPoolId='test', MaxResults=60, NextToken='next')
        self.assertIs(self.helper.NoEcho, True)
        self.helper.Data.update.assert_called_once_with(ClientId='id', ClientSecret='test')

    def test_only_cloudfront_is_a_redirect_target(self):
        handler = self.load('update-cognito-url')['update_cognito_url_handler']
        handler(EVENT, None)
        config = self.api.update_user_pool_client.call_args.kwargs
        self.assertEqual(config['CallbackURLs'], ['https://test/parseauth'])
        self.assertEqual(config['LogoutURLs'], ['https://test/'])

    def test_missing_client_secret_fails_before_returning_data(self):
        for client in [{}, {'ClientSecret': ''}]:
            with self.subTest(client=client):
                handler = self.load('cognito-client-retrieval')['retrieve_cognito_client']
                self.api.list_user_pool_clients.return_value = {
                    'UserPoolClients': [{'ClientName': 'AmazonOpenSearchService-demo', 'ClientId': 'id'}]
                }
                self.api.describe_user_pool_client.return_value = {'UserPoolClient': client}
                with self.assertRaisesRegex(ValueError, 'confidential Cognito app client'):
                    handler(EVENT, None)
                self.helper.Data.update.assert_not_called()
