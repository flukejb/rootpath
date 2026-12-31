# The server has no IPv4 route to the internet and GitHub has no IPv6, so the app
# is delivered through S3. This packs the same commit the module was loaded from.
data "archive_file" "app" {
  type             = "zip"
  source_dir       = "${path.module}/../.."
  output_path      = "${path.root}/.terraform/${var.name}-app.zip"
  output_file_mode = "0755"
  excludes = [
    ".git", ".git/**", ".github/**", ".venv/**", "deploy/aws/**", "tests/**",
    "**/__pycache__/**", "**/.terraform/**",
  ]
}

resource "aws_s3_bucket" "app" {
  bucket_prefix = "${var.name}-app-"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "app" {
  bucket                  = aws_s3_bucket.app.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "app_bucket" {
  # Lets the server download the bundle without any AWS credentials on it.
  statement {
    sid       = "ReadFromTheVpc"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.app.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceVpce"
      values   = [var.s3_endpoint_id]
    }
  }

  statement {
    sid       = "HttpsOnly"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.app.arn, "${aws_s3_bucket.app.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "app" {
  bucket     = aws_s3_bucket.app.id
  policy     = data.aws_iam_policy_document.app_bucket.json
  depends_on = [aws_s3_bucket_public_access_block.app]
}

resource "aws_s3_object" "app" {
  bucket = aws_s3_bucket.app.id
  key    = "app-${data.archive_file.app.output_sha256}.zip"
  source = data.archive_file.app.output_path

  # A new bundle must exist before the server that downloads it.
  lifecycle {
    create_before_destroy = true
  }
}
