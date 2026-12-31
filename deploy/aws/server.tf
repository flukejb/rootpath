data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/26.04/stable/current/arm64/hvm/ebs-gp3/ami-id"
}

data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

data "aws_subnet" "server" {
  id = var.subnet_id
}

resource "aws_security_group" "server" {
  name_prefix = "${var.name}-server-"
  description = "RootPath server: CloudFront in, updates out"
  vpc_id      = var.vpc_id

  tags = { Name = "${var.name}-server" }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_vpc_security_group_ingress_rule" "cloudfront" {
  security_group_id = aws_security_group.server.id
  description       = "Web traffic from CloudFront"
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  ip_protocol       = "tcp"
  from_port         = local.web_port
  to_port           = local.web_port
}

resource "aws_vpc_security_group_ingress_rule" "ssh" {
  security_group_id            = aws_security_group.server.id
  description                  = "SSH from the Instance Connect Endpoint"
  referenced_security_group_id = var.admin_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = 22
  to_port                      = 22
}

resource "aws_vpc_security_group_egress_rule" "web" {
  for_each = { http = 80, https = 443 }

  security_group_id = aws_security_group.server.id
  description       = "Ubuntu packages and the base image, over IPv6"
  cidr_ipv6         = "::/0"
  ip_protocol       = "tcp"
  from_port         = each.value
  to_port           = each.value
}

resource "aws_vpc_security_group_egress_rule" "s3" {
  security_group_id = aws_security_group.server.id
  description       = "App bundle from S3"
  prefix_list_id    = var.s3_prefix_list_id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

locals {
  web_port = 8080
}

# Progress lives on its own disk, so replacing the server keeps it.
resource "aws_ebs_volume" "data" {
  availability_zone = data.aws_subnet.server.availability_zone
  size              = 1
  type              = "gp3"
  encrypted         = true

  tags = { Name = "${var.name}-data" }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_instance" "server" {
  ami                         = data.aws_ssm_parameter.ubuntu.insecure_value
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = [aws_security_group.server.id]
  associate_public_ip_address = false
  ipv6_address_count          = 1
  user_data_replace_on_change = true

  user_data = templatefile("${path.module}/user-data.sh.tftpl", {
    bundle_url  = "https://${aws_s3_bucket.app.bucket_regional_domain_name}/${aws_s3_object.app.key}"
    bundle_sha  = data.archive_file.app.output_sha256
    data_device = "/dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_${replace(aws_ebs_volume.data.id, "-", "")}"
    lab_memory  = var.lab_memory
    web_port    = local.web_port
  })

  # Slows down when out of CPU credits instead of billing for extra ones.
  credit_specification {
    cpu_credits = "standard"
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_size = 10
    volume_type = "gp3"
    encrypted   = true
  }

  tags = { Name = var.name }

  # A CloudFront VPC origin can't be changed while in use, so a new server gets a
  # new origin, and CloudFront switches over before the old pair is removed.
  lifecycle {
    create_before_destroy = true
    ignore_changes        = [ami] # Ubuntu patches itself. Don't rebuild for each new image.
  }

  depends_on = [
    aws_s3_bucket_policy.app,
    aws_vpc_security_group_egress_rule.s3,
    aws_vpc_security_group_egress_rule.web,
  ]
}

resource "aws_volume_attachment" "data" {
  device_name                    = "/dev/sdf"
  volume_id                      = aws_ebs_volume.data.id
  instance_id                    = aws_instance.server.id
  stop_instance_before_detaching = true
}
