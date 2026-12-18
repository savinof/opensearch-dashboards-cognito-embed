# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

import boto3
from crhelper import CfnResource

helper = CfnResource()
client_cognito_idp = boto3.client('cognito-idp')

@helper.create
@helper.update
def update_cognito_url_handler(event,context):
    user_pool_id = event['ResourceProperties']['UserPoolId']
    client_id = event['ResourceProperties']['ClientId']
    cloud_front_domain_name = event['ResourceProperties']['CloudFrontDistributionUrl']

    client_cognito_idp.update_user_pool_client(
        UserPoolId=user_pool_id,
        ClientId=client_id,
        CallbackURLs=[
            'https://'+cloud_front_domain_name+'/parseauth',
        ],
        LogoutURLs=[
            'https://'+cloud_front_domain_name+'/',
        ],
        SupportedIdentityProviders=[
            'COGNITO'
        ],
        AllowedOAuthFlows=[
            'code'
        ],
        AllowedOAuthScopes=[
            'openid',
            'email',
            'profile',
            'phone'
        ],
        AllowedOAuthFlowsUserPoolClient=True
        )

@helper.delete
def no_op(_, __):
    print("Delete custom resource")

def handler(event, context):
    helper(event, context)
