# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

import boto3
from crhelper import CfnResource

helper = CfnResource()

cognito_idp = boto3.client('cognito-idp')

@helper.create
@helper.update
def retrieve_cognito_client(event, context):
    pool = event['ResourceProperties']['UserPoolId']
    request = {'UserPoolId': pool, 'MaxResults': 60}
    matches = []
    while True:
        page = cognito_idp.list_user_pool_clients(**request)
        matches.extend(
            client['ClientId'] for client in page['UserPoolClients']
            if client['ClientName'].lower().startswith('amazonopensearchservice')
        )
        if not page.get('NextToken'):
            break
        request['NextToken'] = page['NextToken']
    if len(matches) != 1:
        raise ValueError(f'Expected one OpenSearch client, found {len(matches)}')

    client = cognito_idp.describe_user_pool_client(
        UserPoolId=pool, ClientId=matches[0]
    )['UserPoolClient']
    secret = client.get('ClientSecret')
    if not secret:
        raise ValueError('OpenSearch requires a confidential Cognito app client with a client secret')
    helper.NoEcho = True
    helper.Data.update(ClientId=matches[0], ClientSecret=secret)


@helper.delete
def no_op(_, __):
    print("Delete custom resource")

def handler(event, context):
    helper(event, context)
