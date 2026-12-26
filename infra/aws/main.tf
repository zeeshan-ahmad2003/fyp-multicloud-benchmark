terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "ap-southeast-1"
}

resource "aws_s3_bucket" "media" {
  bucket_prefix = "fyp-media-"
}

output "bucket_name" {
  value = aws_s3_bucket.media.bucket
}
