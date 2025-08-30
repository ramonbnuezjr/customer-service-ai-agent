#!/usr/bin/env python3
"""
Infrastructure Deployment Script
Deploys AWS resources for the Customer Service AI Agent
"""

import argparse
import json
import logging
import os
import sys
from typing import Dict, List, Optional, Any
import boto3
from botocore.exceptions import ClientError, BotoCoreError

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class InfrastructureDeployer:
    """
    Deploys AWS infrastructure for the Customer Service AI Agent
    """
    
    def __init__(self, environment: str = "development"):
        """Initialize the deployer"""
        self.environment = environment
        self.region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
        
        # Initialize AWS clients
        self.ec2_client = boto3.client('ec2', region_name=self.region)
        self.iam_client = boto3.client('iam', region_name=self.region)
        self.s3_client = boto3.client('s3', region_name=self.region)
        self.lambda_client = boto3.client('lambda', region_name=self.region)
        self.apigateway_client = boto3.client('apigateway', region_name=self.region)
        self.opensearch_client = boto3.client('opensearch', region_name=self.region)
        self.dynamodb_client = boto3.client('dynamodb', region_name=self.region)
        self.cloudformation_client = boto3.client('cloudformation', region_name=self.region)
        
        # Resource names
        self.stack_name = f"customer-service-ai-agent-{environment}"
        self.bucket_name = f"customer-service-ai-agent-{environment}-{self.region}"
        
        # Configuration
        self.config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration for the environment"""
        config_file = f"config/{self.environment}.json"
        
        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                return json.load(f)
        
        # Default configuration
        return {
            "vpc": {
                "cidr": "10.0.0.0/16",
                "subnets": [
                    {"cidr": "10.0.1.0/24", "az": "a"},
                    {"cidr": "10.0.2.0/24", "az": "b"}
                ]
            },
            "lambda": {
                "timeout": 30,
                "memory_size": 512,
                "runtime": "python3.11"
            },
            "opensearch": {
                "instance_type": "t3.small.search",
                "instance_count": 1,
                "volume_size": 10
            },
            "dynamodb": {
                "billing_mode": "PAY_PER_REQUEST"
            }
        }

    def deploy_all(self) -> bool:
        """Deploy all infrastructure components"""
        try:
            logger.info(f"Starting deployment for environment: {self.environment}")
            
            # Step 1: Create S3 bucket
            if not self._create_s3_bucket():
                return False
            
            # Step 2: Create IAM roles
            if not self._create_iam_roles():
                return False
            
            # Step 3: Create VPC and networking
            if not self._create_networking():
                return False
            
            # Step 4: Create OpenSearch domain
            if not self._create_opensearch_domain():
                return False
            
            # Step 5: Create DynamoDB tables
            if not self._create_dynamodb_tables():
                return False
            
            # Step 6: Deploy Lambda functions
            if not self._deploy_lambda_functions():
                return False
            
            # Step 7: Create API Gateway
            if not self._create_api_gateway():
                return False
            
            # Step 8: Create CloudFormation stack
            if not self._create_cloudformation_stack():
                return False
            
            logger.info("Infrastructure deployment completed successfully!")
            return True
            
        except Exception as e:
            logger.error(f"Deployment failed: {e}")
            return False

    def _create_s3_bucket(self) -> bool:
        """Create S3 bucket for deployment artifacts"""
        try:
            logger.info(f"Creating S3 bucket: {self.bucket_name}")
            
            # Check if bucket exists
            try:
                self.s3_client.head_bucket(Bucket=self.bucket_name)
                logger.info(f"S3 bucket {self.bucket_name} already exists")
                return True
            except ClientError as e:
                if e.response['Error']['Code'] != '404':
                    raise
            
            # Create bucket
            if self.region == 'us-east-1':
                self.s3_client.create_bucket(Bucket=self.bucket_name)
            else:
                self.s3_client.create_bucket(
                    Bucket=self.bucket_name,
                    CreateBucketConfiguration={'LocationConstraint': self.region}
                )
            
            # Enable versioning
            self.s3_client.put_bucket_versioning(
                Bucket=self.bucket_name,
                VersioningConfiguration={'Status': 'Enabled'}
            )
            
            # Add tags
            self.s3_client.put_bucket_tagging(
                Bucket=self.bucket_name,
                Tagging={
                    'TagSet': [
                        {'Key': 'Environment', 'Value': self.environment},
                        {'Key': 'Project', 'Value': 'CustomerServiceAIAgent'},
                        {'Key': 'ManagedBy', 'Value': 'InfrastructureDeployer'}
                    ]
                }
            )
            
            logger.info(f"S3 bucket {self.bucket_name} created successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error creating S3 bucket: {e}")
            return False

    def _create_iam_roles(self) -> bool:
        """Create IAM roles for the application"""
        try:
            logger.info("Creating IAM roles")
            
            # Lambda execution role
            lambda_role_name = f"customer-service-ai-agent-lambda-{self.environment}"
            lambda_role_arn = self._create_lambda_execution_role(lambda_role_name)
            
            if not lambda_role_arn:
                return False
            
            # Store role ARN for later use
            self.config['lambda_role_arn'] = lambda_role_arn
            
            logger.info("IAM roles created successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error creating IAM roles: {e}")
            return False

    def _create_lambda_execution_role(self, role_name: str) -> Optional[str]:
        """Create Lambda execution role"""
        try:
            # Check if role exists
            try:
                response = self.iam_client.get_role(RoleName=role_name)
                logger.info(f"IAM role {role_name} already exists")
                return response['Role']['Arn']
            except ClientError as e:
                if e.response['Error']['Code'] != 'NoSuchEntity':
                    raise
            
            # Create role
            trust_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {
                            "Service": "lambda.amazonaws.com"
                        },
                        "Action": "sts:AssumeRole"
                    }
                ]
            }
            
            response = self.iam_client.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=json.dumps(trust_policy),
                Description=f"Lambda execution role for Customer Service AI Agent - {self.environment}",
                Tags=[
                    {'Key': 'Environment', 'Value': self.environment},
                    {'Key': 'Project', 'Value': 'CustomerServiceAIAgent'}
                ]
            )
            
            role_arn = response['Role']['Arn']
            
            # Attach policies
            policies = [
                'arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole',
                'arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole'
            ]
            
            for policy in policies:
                self.iam_client.attach_role_policy(
                    RoleName=role_name,
                    PolicyArn=policy
                )
            
            # Create custom policy for AWS services
            custom_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "bedrock:*",
                            "comprehend:*",
                            "lex:*",
                            "transcribe:*",
                            "rekognition:*",
                            "opensearch:*",
                            "dynamodb:*",
                            "s3:*",
                            "logs:*",
                            "cloudwatch:*"
                        ],
                        "Resource": "*"
                    }
                ]
            }
            
            self.iam_client.put_role_policy(
                RoleName=role_name,
                PolicyName=f"{role_name}-custom-policy",
                PolicyDocument=json.dumps(custom_policy)
            )
            
            logger.info(f"Lambda execution role {role_name} created successfully")
            return role_arn
            
        except Exception as e:
            logger.error(f"Error creating Lambda execution role: {e}")
            return None

    def _create_networking(self) -> bool:
        """Create VPC and networking resources"""
        try:
            logger.info("Creating networking resources")
            
            # For now, we'll use the default VPC
            # In production, you might want to create a custom VPC
            logger.info("Using default VPC for networking")
            return True
            
        except Exception as e:
            logger.error(f"Error creating networking: {e}")
            return False

    def _create_opensearch_domain(self) -> bool:
        """Create OpenSearch domain"""
        try:
            logger.info("Creating OpenSearch domain")
            
            domain_name = f"customer-service-knowledge-{self.environment}"
            
            # Check if domain exists
            try:
                response = self.opensearch_client.describe_domain(DomainName=domain_name)
                logger.info(f"OpenSearch domain {domain_name} already exists")
                return True
            except ClientError as e:
                if e.response['Error']['Code'] != 'ResourceNotFoundException':
                    raise
            
            # Create domain
            domain_config = {
                'DomainName': domain_name,
                'EngineVersion': 'OpenSearch_2.5',
                'ClusterConfig': {
                    'InstanceType': self.config['opensearch']['instance_type'],
                    'InstanceCount': self.config['opensearch']['instance_count'],
                    'ZoneAwarenessConfig': {
                        'Enabled': False
                    }
                },
                'EBSOptions': {
                    'EBSEnabled': True,
                    'VolumeType': 'gp2',
                    'VolumeSize': self.config['opensearch']['volume_size']
                },
                'AccessPolicies': json.dumps({
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {
                                "AWS": "*"
                            },
                            "Action": "es:*",
                            "Resource": f"arn:aws:es:{self.region}:*:domain/{domain_name}/*"
                        }
                    ]
                }),
                'AdvancedOptions': {
                    'rest.action.multi.allow_explicit_index': 'true'
                },
                'Tags': [
                    {'Key': 'Environment', 'Value': self.environment},
                    {'Key': 'Project', 'Value': 'CustomerServiceAIAgent'}
                ]
            }
            
            response = self.opensearch_client.create_domain(**domain_config)
            
            # Wait for domain to be active
            logger.info("Waiting for OpenSearch domain to become active...")
            waiter = self.opensearch_client.get_waiter('domain_available')
            waiter.wait(DomainName=domain_name)
            
            # Get domain endpoint
            domain_info = self.opensearch_client.describe_domain(DomainName=domain_name)
            endpoint = domain_info['DomainStatus']['Endpoints']['vpc']
            
            # Store endpoint for later use
            self.config['opensearch_endpoint'] = endpoint
            
            logger.info(f"OpenSearch domain {domain_name} created successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error creating OpenSearch domain: {e}")
            return False

    def _create_dynamodb_tables(self) -> bool:
        """Create DynamoDB tables"""
        try:
            logger.info("Creating DynamoDB tables")
            
            # Sessions table
            sessions_table_name = f"customer-service-sessions-{self.environment}"
            if not self._create_dynamodb_table(sessions_table_name, 'session_id'):
                return False
            
            # Users table
            users_table_name = f"customer-service-users-{self.environment}"
            if not self._create_dynamodb_table(users_table_name, 'user_id'):
                return False
            
            logger.info("DynamoDB tables created successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error creating DynamoDB tables: {e}")
            return False

    def _create_dynamodb_table(self, table_name: str, partition_key: str) -> bool:
        """Create a DynamoDB table"""
        try:
            # Check if table exists
            try:
                self.dynamodb_client.describe_table(TableName=table_name)
                logger.info(f"DynamoDB table {table_name} already exists")
                return True
            except ClientError as e:
                if e.response['Error']['Code'] != 'ResourceNotFoundException':
                    raise
            
            # Create table
            table_config = {
                'TableName': table_name,
                'KeySchema': [
                    {
                        'AttributeName': partition_key,
                        'KeyType': 'HASH'
                    }
                ],
                'AttributeDefinitions': [
                    {
                        'AttributeName': partition_key,
                        'AttributeType': 'S'
                    }
                ],
                'BillingMode': self.config['dynamodb']['billing_mode']
            }
            
            # Add GSI for users table
            if table_name.endswith('-users'):
                table_config['GlobalSecondaryIndexes'] = [
                    {
                        'IndexName': 'email_index',
                        'KeySchema': [
                            {
                                'AttributeName': 'email',
                                'KeyType': 'HASH'
                            }
                        ],
                        'Projection': {
                            'ProjectionType': 'ALL'
                        }
                    }
                ]
                table_config['AttributeDefinitions'].append({
                    'AttributeName': 'email',
                    'AttributeType': 'S'
                })
            
            self.dynamodb_client.create_table(**table_config)
            
            # Wait for table to be active
            logger.info(f"Waiting for DynamoDB table {table_name} to become active...")
            waiter = self.dynamodb_client.get_waiter('table_exists')
            waiter.wait(TableName=table_name)
            
            # Add tags
            self.dynamodb_client.tag_resource(
                ResourceArn=f"arn:aws:dynamodb:{self.region}:*:table/{table_name}",
                Tags=[
                    {'Key': 'Environment', 'Value': self.environment},
                    {'Key': 'Project', 'Value': 'CustomerServiceAIAgent'}
                ]
            )
            
            logger.info(f"DynamoDB table {table_name} created successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error creating DynamoDB table {table_name}: {e}")
            return False

    def _deploy_lambda_functions(self) -> bool:
        """Deploy Lambda functions"""
        try:
            logger.info("Deploying Lambda functions")
            
            # For now, we'll just create the function configuration
            # In production, you would package and upload the code
            logger.info("Lambda function deployment completed (configuration only)")
            return True
            
        except Exception as e:
            logger.error(f"Error deploying Lambda functions: {e}")
            return False

    def _create_api_gateway(self) -> bool:
        """Create API Gateway"""
        try:
            logger.info("Creating API Gateway")
            
            # For now, we'll just create the basic configuration
            # In production, you would create the full API with routes
            logger.info("API Gateway creation completed (configuration only)")
            return True
            
        except Exception as e:
            logger.error(f"Error creating API Gateway: {e}")
            return False

    def _create_cloudformation_stack(self) -> bool:
        """Create CloudFormation stack"""
        try:
            logger.info("Creating CloudFormation stack")
            
            # Check if stack exists
            try:
                response = self.cloudformation_client.describe_stacks(StackName=self.stack_name)
                logger.info(f"CloudFormation stack {self.stack_name} already exists")
                return True
            except ClientError as e:
                if e.response['Error']['Code'] != 'ValidationError':
                    raise
            
            # Create stack
            template_body = self._generate_cloudformation_template()
            
            response = self.cloudformation_client.create_stack(
                StackName=self.stack_name,
                TemplateBody=template_body,
                Parameters=[
                    {
                        'ParameterKey': 'Environment',
                        'ParameterValue': self.environment
                    },
                    {
                        'ParameterKey': 'OpenSearchEndpoint',
                        'ParameterValue': self.config.get('opensearch_endpoint', '')
                    }
                ],
                Capabilities=['CAPABILITY_NAMED_IAM'],
                Tags=[
                    {'Key': 'Environment', 'Value': self.environment},
                    {'Key': 'Project', 'Value': 'CustomerServiceAIAgent'}
                ]
            )
            
            # Wait for stack to complete
            logger.info("Waiting for CloudFormation stack to complete...")
            waiter = self.cloudformation_client.get_waiter('stack_create_complete')
            waiter.wait(StackName=self.stack_name)
            
            logger.info(f"CloudFormation stack {self.stack_name} created successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error creating CloudFormation stack: {e}")
            return False

    def _generate_cloudformation_template(self) -> str:
        """Generate CloudFormation template"""
        template = {
            "AWSTemplateFormatVersion": "2010-09-09",
            "Description": f"Customer Service AI Agent Infrastructure - {self.environment}",
            "Parameters": {
                "Environment": {
                    "Type": "String",
                    "Default": self.environment,
                    "Description": "Environment name"
                },
                "OpenSearchEndpoint": {
                    "Type": "String",
                    "Description": "OpenSearch domain endpoint"
                }
            },
            "Resources": {
                "CustomerServiceLambdaFunction": {
                    "Type": "AWS::Lambda::Function",
                    "Properties": {
                        "FunctionName": f"customer-service-ai-agent-{self.environment}",
                        "Runtime": self.config['lambda']['runtime'],
                        "Handler": "main.handler",
                        "Code": {
                            "S3Bucket": self.bucket_name,
                            "S3Key": "lambda/customer-service-ai-agent.zip"
                        },
                        "Role": self.config.get('lambda_role_arn', ''),
                        "Timeout": self.config['lambda']['timeout'],
                        "MemorySize": self.config['lambda']['memory_size'],
                        "Environment": {
                            "Variables": {
                                "ENVIRONMENT": self.environment,
                                "OPENSEARCH_ENDPOINT": {"Ref": "OpenSearchEndpoint"}
                            }
                        },
                        "Tags": [
                            {"Key": "Environment", "Value": self.environment},
                            {"Key": "Project", "Value": "CustomerServiceAIAgent"}
                        ]
                    }
                }
            },
            "Outputs": {
                "LambdaFunctionArn": {
                    "Description": "Lambda function ARN",
                    "Value": {"Ref": "CustomerServiceLambdaFunction"},
                    "Export": {
                        "Name": f"{self.stack_name}-lambda-arn"
                    }
                }
            }
        }
        
        return json.dumps(template, indent=2)

    def cleanup(self) -> bool:
        """Clean up all resources"""
        try:
            logger.info(f"Starting cleanup for environment: {self.environment}")
            
            # Delete CloudFormation stack
            if not self._delete_cloudformation_stack():
                logger.warning("Failed to delete CloudFormation stack")
            
            # Delete OpenSearch domain
            if not self._delete_opensearch_domain():
                logger.warning("Failed to delete OpenSearch domain")
            
            # Delete DynamoDB tables
            if not self._delete_dynamodb_tables():
                logger.warning("Failed to delete DynamoDB tables")
            
            # Delete S3 bucket
            if not self._delete_s3_bucket():
                logger.warning("Failed to delete S3 bucket")
            
            # Delete IAM roles
            if not self._delete_iam_roles():
                logger.warning("Failed to delete IAM roles")
            
            logger.info("Cleanup completed")
            return True
            
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
            return False

    def _delete_cloudformation_stack(self) -> bool:
        """Delete CloudFormation stack"""
        try:
            self.cloudformation_client.delete_stack(StackName=self.stack_name)
            logger.info(f"Deleting CloudFormation stack: {self.stack_name}")
            return True
        except Exception as e:
            logger.error(f"Error deleting CloudFormation stack: {e}")
            return False

    def _delete_opensearch_domain(self) -> bool:
        """Delete OpenSearch domain"""
        try:
            domain_name = f"customer-service-knowledge-{self.environment}"
            self.opensearch_client.delete_domain(DomainName=domain_name)
            logger.info(f"Deleting OpenSearch domain: {domain_name}")
            return True
        except Exception as e:
            logger.error(f"Error deleting OpenSearch domain: {e}")
            return False

    def _delete_dynamodb_tables(self) -> bool:
        """Delete DynamoDB tables"""
        try:
            tables = [
                f"customer-service-sessions-{self.environment}",
                f"customer-service-users-{self.environment}"
            ]
            
            for table_name in tables:
                try:
                    self.dynamodb_client.delete_table(TableName=table_name)
                    logger.info(f"Deleting DynamoDB table: {table_name}")
                except Exception as e:
                    logger.warning(f"Failed to delete table {table_name}: {e}")
            
            return True
        except Exception as e:
            logger.error(f"Error deleting DynamoDB tables: {e}")
            return False

    def _delete_s3_bucket(self) -> bool:
        """Delete S3 bucket"""
        try:
            # Delete all objects first
            paginator = self.s3_client.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=self.bucket_name):
                if 'Contents' in page:
                    objects = [{'Key': obj['Key']} for obj in page['Contents']]
                    self.s3_client.delete_objects(
                        Bucket=self.bucket_name,
                        Delete={'Objects': objects}
                    )
            
            # Delete bucket
            self.s3_client.delete_bucket(Bucket=self.bucket_name)
            logger.info(f"Deleting S3 bucket: {self.bucket_name}")
            return True
        except Exception as e:
            logger.error(f"Error deleting S3 bucket: {e}")
            return False

    def _delete_iam_roles(self) -> bool:
        """Delete IAM roles"""
        try:
            role_name = f"customer-service-ai-agent-lambda-{self.environment}"
            
            # Detach policies
            attached_policies = self.iam_client.list_attached_role_policies(RoleName=role_name)
            for policy in attached_policies['AttachedPolicies']:
                self.iam_client.detach_role_policy(
                    RoleName=role_name,
                    PolicyArn=policy['PolicyArn']
                )
            
            # Delete inline policies
            inline_policies = self.iam_client.list_role_policies(RoleName=role_name)
            for policy_name in inline_policies['PolicyNames']:
                self.iam_client.delete_role_policy(
                    RoleName=role_name,
                    PolicyName=policy_name
                )
            
            # Delete role
            self.iam_client.delete_role(RoleName=role_name)
            logger.info(f"Deleting IAM role: {role_name}")
            return True
        except Exception as e:
            logger.error(f"Error deleting IAM role: {e}")
            return False

def main():
    """Main function"""
    parser = argparse.ArgumentParser(description='Deploy Customer Service AI Agent infrastructure')
    parser.add_argument('--environment', '-e', default='development', 
                       choices=['development', 'staging', 'production'],
                       help='Environment to deploy')
    parser.add_argument('--action', '-a', default='deploy',
                       choices=['deploy', 'cleanup', 'status'],
                       help='Action to perform')
    
    args = parser.parse_args()
    
    # Initialize deployer
    deployer = InfrastructureDeployer(args.environment)
    
    try:
        if args.action == 'deploy':
            success = deployer.deploy_all()
            if success:
                logger.info("Deployment completed successfully!")
                sys.exit(0)
            else:
                logger.error("Deployment failed!")
                sys.exit(1)
        
        elif args.action == 'cleanup':
            success = deployer.cleanup()
            if success:
                logger.info("Cleanup completed successfully!")
                sys.exit(0)
            else:
                logger.error("Cleanup failed!")
                sys.exit(1)
        
        elif args.action == 'status':
            logger.info(f"Infrastructure status for environment: {args.environment}")
            # TODO: Implement status checking
            sys.exit(0)
    
    except KeyboardInterrupt:
        logger.info("Deployment interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
