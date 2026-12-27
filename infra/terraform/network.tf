# A small network of the studio's own, which goes with the rest. Both subnets are public: nodes in
# private ones would need a NAT gateway, and that costs more than half a node.

resource "aws_vpc" "studio" {
  cidr_block = var.vpc_cidr

  # Nodes find the private address of the Kubernetes API by its name.
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = { Name = var.app_name }
}

data "aws_availability_zones" "available" {
  state = "available"

  # Local zones have no EKS control plane.
  filter {
    name   = "opt-in-status"
    values = ["opt-in-not-required"]
  }

  # AWS names these three as zones where it can't put a control plane.
  exclude_zone_ids = ["use1-az3", "usw1-az2", "cac1-az3"]
}

# EKS asks for two zones, also when there is one node.
# The nodes have public addresses, because a NAT gateway would cost more than half a node. No port is open to them.
#trivy:ignore:AWS-0164
resource "aws_subnet" "public" {
  count = 2

  vpc_id                  = aws_vpc.studio.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 4, count.index)
  availability_zone       = data.aws_availability_zones.available.names[count.index]
  map_public_ip_on_launch = true

  # Without the tags, a Service of type LoadBalancer finds no subnet and stays <pending>.
  tags = {
    Name                                    = "${var.app_name}-public-${count.index + 1}"
    "kubernetes.io/role/elb"                = "1"
    "kubernetes.io/cluster/${var.app_name}" = "shared"
  }
}

resource "aws_internet_gateway" "studio" {
  vpc_id = aws_vpc.studio.id

  tags = { Name = var.app_name }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.studio.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.studio.id
  }

  tags = { Name = "${var.app_name}-public" }
}

resource "aws_route_table_association" "public" {
  count = length(aws_subnet.public)

  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

# Files go to S3 inside AWS's network. A gateway endpoint costs nothing.
resource "aws_vpc_endpoint" "s3" {
  vpc_id          = aws_vpc.studio.id
  service_name    = "com.amazonaws.${var.aws_region}.s3"
  route_table_ids = [aws_route_table.public.id]

  tags = { Name = "${var.app_name}-s3" }
}

# There is no security group here: EKS makes one for the cluster and its nodes, which lets in
# nothing but the cluster itself. A load balancer adds the one port it needs.
