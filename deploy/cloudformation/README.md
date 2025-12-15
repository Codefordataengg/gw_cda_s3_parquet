# Guidewire CDA S3 Copy Pipeline - CloudFormation Deployment Guide

## Overview

This directory contains CloudFormation templates to deploy the complete Guidewire CDA S3 Copy Pipeline infrastructure.

## Template Structure

```
cloudformation/
├── 00-master-stack.yaml          # Master stack (deploys all as nested stacks)
├── 01-iam-roles-policies.yaml    # IAM roles and policies (DEPLOY FIRST)
├── 02-glue-job.yaml              # Glue job, alarms, and dashboard
├── 03-step-functions.yaml        # Step Functions state machine
├── 04-glue-workflow.yaml         # Glue Workflow and Lambda trigger
├── 05-eventbridge-rules.yaml     # EventBridge rules and DLQ
└── README.md                     # This file
```

## Deployment Order

If deploying individually, deploy in this order:

```
┌─────────────────────────────────┐
│  1. 01-iam-roles-policies.yaml  │  ← Deploy FIRST (no dependencies)
└─────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────┐
│  2. 02-glue-job.yaml            │  ← Depends on IAM stack
└─────────────────────────────────┘
                │
        ┌───────┴───────┐
        ▼               ▼
┌───────────────┐ ┌───────────────┐
│ 03-step-      │ │ 04-glue-      │  ← Choose one or both
│ functions.yaml│ │ workflow.yaml │
└───────────────┘ └───────────────┘
        │               │
        └───────┬───────┘
                ▼
┌─────────────────────────────────┐
│  5. 05-eventbridge-rules.yaml   │  ← Deploy LAST
└─────────────────────────────────┘
```

---

## Option 1: Deploy Using Master Stack (Recommended)

The master stack deploys all resources as nested stacks.

### Prerequisites

1. Upload all templates to an S3 bucket:
   ```bash
   aws s3 sync . s3://your-templates-bucket/cloudformation/
   ```

2. Upload Glue job scripts to S3:
   ```bash
   cd ../..
   zip -r guidewire_s3_copy_package.zip src/
   aws s3 cp guidewire_s3_copy_package.zip s3://your-glue-scripts-bucket/scripts/guidewire-s3-copy/
   aws s3 cp src/main.py s3://your-glue-scripts-bucket/scripts/guidewire-s3-copy/
   ```

### Deploy Master Stack

```bash
aws cloudformation create-stack \
  --stack-name guidewire-cda-pipeline-dev \
  --template-url https://your-templates-bucket.s3.amazonaws.com/cloudformation/00-master-stack.yaml \
  --parameters \
    ParameterKey=Environment,ParameterValue=dev \
    ParameterKey=TemplatesBucketName,ParameterValue=your-templates-bucket \
    ParameterKey=GuidewireAccountId,ParameterValue=123456789012 \
    ParameterKey=SourceBucketName,ParameterValue=guidewire-cda-bucket \
    ParameterKey=TargetBucketName,ParameterValue=your-target-bucket \
    ParameterKey=GlueScriptsBucketName,ParameterValue=your-glue-scripts-bucket \
    ParameterKey=OrchestrationMethod,ParameterValue=both \
    ParameterKey=AlertEmailAddress,ParameterValue=alerts@yourcompany.com \
  --capabilities CAPABILITY_NAMED_IAM \
  --tags Key=Project,Value=GuidewireCDA Key=Environment,Value=dev
```

---

## Option 2: Deploy Individual Stacks

### Step 1: Deploy IAM Roles and Policies

```bash
aws cloudformation create-stack \
  --stack-name guidewire-iam-stack-dev \
  --template-body file://01-iam-roles-policies.yaml \
  --parameters \
    ParameterKey=Environment,ParameterValue=dev \
    ParameterKey=GuidewireAccountId,ParameterValue=123456789012 \
    ParameterKey=GuidewireCrossAccountRoleName,ParameterValue=GuidewireCDAAccessRole \
    ParameterKey=TargetS3BucketName,ParameterValue=your-target-bucket \
    ParameterKey=GlueScriptsBucketName,ParameterValue=your-glue-scripts-bucket \
  --capabilities CAPABILITY_NAMED_IAM \
  --tags Key=Project,Value=GuidewireCDA
```

Wait for completion:
```bash
aws cloudformation wait stack-create-complete --stack-name guidewire-iam-stack-dev
```

### Step 2: Deploy Glue Job

```bash
aws cloudformation create-stack \
  --stack-name guidewire-glue-job-stack-dev \
  --template-body file://02-glue-job.yaml \
  --parameters \
    ParameterKey=Environment,ParameterValue=dev \
    ParameterKey=IAMStackName,ParameterValue=guidewire-iam-stack-dev \
    ParameterKey=SourceBucketName,ParameterValue=guidewire-cda-bucket \
    ParameterKey=TargetBucketName,ParameterValue=your-target-bucket \
    ParameterKey=GlueScriptsBucketName,ParameterValue=your-glue-scripts-bucket \
    ParameterKey=CrossAccountRoleArn,ParameterValue=arn:aws:iam::123456789012:role/GuidewireCDAAccessRole \
    ParameterKey=AlertEmailAddress,ParameterValue=alerts@yourcompany.com \
  --tags Key=Project,Value=GuidewireCDA
```

### Step 3A: Deploy Step Functions (If Using)

```bash
aws cloudformation create-stack \
  --stack-name guidewire-stepfunctions-stack-dev \
  --template-body file://03-step-functions.yaml \
  --parameters \
    ParameterKey=Environment,ParameterValue=dev \
    ParameterKey=IAMStackName,ParameterValue=guidewire-iam-stack-dev \
    ParameterKey=GlueJobStackName,ParameterValue=guidewire-glue-job-stack-dev \
  --tags Key=Project,Value=GuidewireCDA
```

### Step 3B: Deploy Glue Workflow (If Using)

```bash
aws cloudformation create-stack \
  --stack-name guidewire-glue-workflow-stack-dev \
  --template-body file://04-glue-workflow.yaml \
  --parameters \
    ParameterKey=Environment,ParameterValue=dev \
    ParameterKey=IAMStackName,ParameterValue=guidewire-iam-stack-dev \
    ParameterKey=GlueJobStackName,ParameterValue=guidewire-glue-job-stack-dev \
    ParameterKey=SourceBucketName,ParameterValue=guidewire-cda-bucket \
    ParameterKey=TargetBucketName,ParameterValue=your-target-bucket \
    ParameterKey=CrossAccountRoleArn,ParameterValue=arn:aws:iam::123456789012:role/GuidewireCDAAccessRole \
  --tags Key=Project,Value=GuidewireCDA
```

### Step 4: Deploy EventBridge Rules

```bash
aws cloudformation create-stack \
  --stack-name guidewire-eventbridge-stack-dev \
  --template-body file://05-eventbridge-rules.yaml \
  --parameters \
    ParameterKey=Environment,ParameterValue=dev \
    ParameterKey=IAMStackName,ParameterValue=guidewire-iam-stack-dev \
    ParameterKey=OrchestrationMethod,ParameterValue=both \
    ParameterKey=StepFunctionsStackName,ParameterValue=guidewire-stepfunctions-stack-dev \
    ParameterKey=GlueWorkflowStackName,ParameterValue=guidewire-glue-workflow-stack-dev \
  --tags Key=Project,Value=GuidewireCDA
```

---

## Parameters Reference

### Common Parameters

| Parameter | Description | Example |
|-----------|-------------|---------|
| `Environment` | Environment name | `dev`, `staging`, `prod` |
| `GuidewireAccountId` | Guidewire AWS Account ID | `123456789012` |
| `SourceBucketName` | Guidewire CDA S3 bucket | `guidewire-cda-bucket` |
| `TargetBucketName` | Your target S3 bucket | `your-data-bucket` |
| `GlueScriptsBucketName` | Bucket with Glue scripts | `your-glue-scripts` |

### Orchestration Parameters

| Parameter | Description | Values |
|-----------|-------------|--------|
| `OrchestrationMethod` | Which orchestration to use | `step-functions`, `glue-workflow`, `both` |

### Job Configuration

| Parameter | Default | Description |
|-----------|---------|-------------|
| `MaxRetries` | 3 | Retry attempts per file |
| `JobTimeout` | 60 | Job timeout (minutes) |
| `MaxConcurrentRuns` | 5 | Concurrent job runs |
| `ContinueOnError` | true | Continue on file failure |

---

## Stack Outputs

After deployment, view outputs:

```bash
aws cloudformation describe-stacks \
  --stack-name guidewire-cda-pipeline-dev \
  --query 'Stacks[0].Outputs'
```

Key outputs:
- `GlueJobName` - Name of the Glue job
- `StepFunctionsArn` - ARN of Step Functions state machine
- `GlueWorkflowName` - Name of Glue Workflow
- `DashboardUrl` - Link to CloudWatch dashboard

---

## Updating Stacks

To update an existing stack:

```bash
aws cloudformation update-stack \
  --stack-name guidewire-cda-pipeline-dev \
  --template-url https://your-templates-bucket.s3.amazonaws.com/cloudformation/00-master-stack.yaml \
  --parameters \
    ParameterKey=Environment,UsePreviousValue=true \
    ParameterKey=MaxRetries,ParameterValue=5 \
  --capabilities CAPABILITY_NAMED_IAM
```

---

## Deleting Stacks

To delete (in reverse order if deployed individually):

```bash
# If using master stack
aws cloudformation delete-stack --stack-name guidewire-cda-pipeline-dev

# If deployed individually (delete in reverse order)
aws cloudformation delete-stack --stack-name guidewire-eventbridge-stack-dev
aws cloudformation delete-stack --stack-name guidewire-glue-workflow-stack-dev
aws cloudformation delete-stack --stack-name guidewire-stepfunctions-stack-dev
aws cloudformation delete-stack --stack-name guidewire-glue-job-stack-dev
aws cloudformation delete-stack --stack-name guidewire-iam-stack-dev
```

---

## Troubleshooting

### Stack Creation Failed

Check events:
```bash
aws cloudformation describe-stack-events \
  --stack-name guidewire-cda-pipeline-dev \
  --query 'StackEvents[?ResourceStatus==`CREATE_FAILED`]'
```

### IAM Permission Errors

Ensure you have permissions to create IAM roles:
- `iam:CreateRole`
- `iam:CreatePolicy`
- `iam:AttachRolePolicy`
- `iam:PassRole`

### Cross-Account Access Issues

1. Verify Guidewire's cross-account role exists
2. Check the trust policy allows your account
3. Ensure role has S3 read permissions on source bucket

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         CloudFormation Stacks                           │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │  01-iam-roles-policies.yaml                                     │    │
│  │  ├── GlueJobExecutionRole                                       │    │
│  │  ├── StepFunctionsExecutionRole                                 │    │
│  │  ├── LambdaExecutionRole                                        │    │
│  │  └── EventBridgeInvocationRole                                  │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                   │                                     │
│                                   ▼                                     │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │  02-glue-job.yaml                                               │    │
│  │  ├── GuidewireS3CopyGlueJob                                     │    │
│  │  ├── CloudWatch Log Group                                       │    │
│  │  ├── CloudWatch Alarms                                          │    │
│  │  └── CloudWatch Dashboard                                       │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                   │                                     │
│                   ┌───────────────┴───────────────┐                     │
│                   ▼                               ▼                     │
│  ┌────────────────────────────┐   ┌────────────────────────────┐        │
│  │  03-step-functions.yaml   │   │  04-glue-workflow.yaml     │        │
│  │  ├── State Machine        │   │  ├── Glue Workflow         │        │
│  │  └── Log Group            │   │  ├── Triggers              │        │
│  └────────────────────────────┘   │  └── Lambda Function       │        │
│                   │               └────────────────────────────┘        │
│                   └───────────────┬───────────────┘                     │
│                                   ▼                                     │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │  05-eventbridge-rules.yaml                                      │    │
│  │  ├── EventBridge Rules (Step Functions + Glue Workflow)         │    │
│  │  ├── Dead Letter Queue                                          │    │
│  │  └── Event Logging                                              │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Support

For issues or questions:
1. Check CloudFormation stack events for errors
2. Review CloudWatch Logs for job execution details
3. Contact the Data Engineering team
