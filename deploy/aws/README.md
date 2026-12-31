# RootPath on AWS

A Terraform module that runs RootPath on one small private server behind CloudFront, with HTTPS and a login. About **$7.50 a month** in us-east-1 with a domain, or $7 without one.

```
browser ── HTTPS + login ── CloudFront ── private link ── server (no public address)
```

- The server has no public IPv4 address. That saves $3.65 a month, and CloudFront is the only way in from the internet.
- CloudFront asks for a username and a long random password before anything reaches the app, then remembers the browser for 30 days.
- Progress is on its own encrypted disk, so replacing the server keeps it. There are no backups of that disk.

## Use it

Your Terraform needs a VPC with:

- an internet gateway attached (CloudFront insists on one, but no route needs it)
- a private dual-stack subnet with outbound IPv6, through an egress-only internet gateway
- an S3 gateway endpoint on that subnet's route table
- an EC2 Instance Connect Endpoint, for SSH

In us-east-1, keep the subnet out of zone `use1-az3`, where CloudFront can't connect to private servers.

```hcl
provider "aws" {
  region = "us-west-2"
}

provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
}

module "rootpath" {
  source = "git::https://github.com/flukejb/rootpath.git//deploy/aws?ref=main" # pin a commit

  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }

  vpc_id                  = aws_vpc.example.id
  subnet_id               = aws_subnet.private.id
  s3_endpoint_id          = aws_vpc_endpoint.s3.id
  s3_prefix_list_id       = aws_vpc_endpoint.s3.prefix_list_id
  admin_security_group_id = aws_security_group.instance_connect.id

  # Optional. Without these it uses a free *.cloudfront.net address.
  domain_name    = "example.click"
  hosted_zone_id = aws_route53_zone.example.zone_id
}

output "url" {
  value = module.rootpath.url
}

output "password" {
  value     = module.rootpath.password
  sensitive = true
}
```

The other settings are in [variables.tf](variables.tf). `running_hours` stops the server overnight to save money.

The first apply takes about 20 minutes, mostly CloudFront. The server then builds the practice machine, so the page can take several more minutes to come up. The password is in `terraform output -raw password`, and in the Terraform state, so keep the state private.

## Look after it

| To | Do |
|----|----|
| Update the app | Change `ref` and apply. The server is replaced, with some downtime. Progress is kept |
| Change the password | `terraform apply -replace=module.rootpath.random_password.login`. This signs every browser out |
| Get a shell | `aws ec2-instance-connect ssh --instance-id ID --connection-type eice --os-user ubuntu` |
| See why it didn't start | On the server: `sudo tail -50 /var/log/cloud-init-output.log` |
| See the app's log | On the server: `sudo journalctl _UID=$(id -u rootpath) -n 50` |
