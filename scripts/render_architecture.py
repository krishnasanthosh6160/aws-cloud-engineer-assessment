"""Render the editable diagram layout to PNG. Optional dependency: Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
W, H = 1800, 1270
im = Image.new("RGB", (W, H), "#f5f7fb")
draw = ImageDraw.Draw(im)


def font(size, bold=False):
    names = ["C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for name in names:
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default(size=size)


def box(rect, title, lines=(), fill="#ffffff", border="#cad5e2", title_color="#16304e"):
    draw.rounded_rectangle(rect, radius=14, fill=fill, outline=border, width=2)
    x, y, _, _ = rect
    draw.text((x+18, y+14), title, font=font(24, True), fill=title_color)
    for n, line in enumerate(lines):
        draw.text((x+18, y+52+n*26), line, font=font(20), fill="#45566d")


def arrow(points, color="#54718f", width=3):
    draw.line(points, fill=color, width=width)
    x, y = points[-1]
    px, py = points[-2]
    if y == py:
        s = 1 if x > px else -1
        draw.polygon([(x, y), (x-10*s, y-6), (x-10*s, y+6)], fill=color)
    else:
        s = 1 if y > py else -1
        draw.polygon([(x, y), (x-6, y-10*s), (x+6, y-10*s)], fill=color)


draw.text((50, 32), "ORDER PLATFORM  /  AWS PRODUCTION ARCHITECTURE", font=font(34, True), fill="#132d49")
draw.text((50, 82), "Implemented baseline: ECS Fargate + private RDS PostgreSQL | Two Availability Zones | One Region", font=font(23), fill="#536980")
box((50, 140, 360, 265), "Clients", ["API key + idempotency key", "HTTPS request"])
box((440, 140, 780, 265), "Route 53", ["DNS resolution only", "Alias to load balancer"])
box((860, 140, 1200, 265), "AWS WAF", ["Managed rules", "IP rate limiting"])
box((1280, 140, 1750, 265), "GitHub Actions + OIDC", ["Test / scan / ECR image digest", "Protected deployment environment"])
arrow([(360, 190), (440, 190)])

draw.rounded_rectangle((50, 310, 1200, 1090), radius=20, fill="#eaf0f8", outline="#8ba3c1", width=2)
draw.text((75, 330), "VPC  /  10.42.0.0/16", font=font(25, True), fill="#234465")
box((245, 380, 1005, 480), "Application Load Balancer + ACM", ["Public subnets A + B | HTTPS 443 | HTTP 80 redirects"], fill="#fff3df", border="#e6b567")
arrow([(200, 265), (200, 290), (35, 290), (35, 430), (245, 430)])
arrow([(1030, 265), (1030, 425), (1005, 425)])

for x, label in [(80, "AVAILABILITY ZONE A"), (660, "AVAILABILITY ZONE B")]:
    draw.text((x+10, 510), label, font=font(23, True), fill="#345575")
    box((x, 555, x+510, 665), "Public subnet  /  NAT Gateway", ["Same-AZ outbound HTTPS", "Route to Internet Gateway"], fill="#fff8ec")
    box((x, 710, x+510, 835), "Private app subnet  /  ECS Fargate", ["Non-root FastAPI | No public IP", "Bounded pool: 5 connections / task"], fill="#e7f5f0", border="#82b7a2")
    arrow([(x+255, 710), (x+255, 665)])
    arrow([(x+255, 480), (x+255, 495), (x+525, 495), (x+525, 770), (x+510, 770)])
box((80, 925, 590, 1045), "Isolated DB subnet  /  RDS primary", ["PostgreSQL 16 | Encrypted storage", "TLS 5432 | Restricted DB role"], fill="#e8edff", border="#8a9fcf")
box((660, 925, 1170, 1045), "Isolated DB subnet  /  RDS standby", ["Production Multi-AZ failover", "Not a read-scaling replica"], fill="#e8edff", border="#8a9fcf")
arrow([(335, 835), (335, 925)])
arrow([(915, 835), (915, 880), (470, 880), (470, 925)])
draw.text((100, 865), "TLS / 5432", font=font(18), fill="#345575")
arrow([(590, 990), (660, 990)])

box((1280, 325, 1750, 455), "ECR + Secrets Manager", ["Immutable release images", "Runtime and migration secrets", "Separate execution roles"])
box((1280, 495, 1750, 625), "One-off migration task", ["Private subnet | Alembic", "Master secret only here", "Runs before service rollout"])
box((1280, 665, 1750, 795), "CloudWatch + SNS", ["JSON logs / container insights", "Latency, errors, DB, task alarms", "Confirm alert subscription"])
box((1280, 835, 1750, 965), "Private S3 + CloudTrail", ["Assets and access/audit logs", "Public access blocked", "Encryption / lifecycle / versioning"])
arrow([(1515, 265), (1515, 325)])
arrow([(1515, 455), (1515, 495)])

draw.rounded_rectangle((50, 1130, 1750, 1230), radius=12, fill="#152e49")
draw.text((75, 1147), "SECURITY PATH   Internet :443  >  ALB  >  task :8000  >  RDS :5432", font=font(24, True), fill="#ffffff")
draw.text((75, 1186), "ALB-to-task is private HTTP. RDS Proxy, cache, SQS workers and CloudFront are documented extensions, not deployed here.", font=font(20), fill="#c9d9ea")
im.save(ROOT / "architecture" / "architecture-diagram.png")
print("Rendered architecture/architecture-diagram.png")
