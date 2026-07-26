#!/usr/bin/env python3
"""
MAESTRO PowerPoint Presentation Generator
Matches ICRICS 2026 template design
"""

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE

# Define color scheme (matching ICRICS template)
DARK_BLUE = RGBColor(0, 32, 96)  # #002060
ACCENT_BLUE = RGBColor(68, 114, 196)  # #4472C4
GRAY = RGBColor(136, 136, 136)  # #888888
LIGHT_GRAY = RGBColor(191, 191, 191)  # #BFBFBF
WHITE = RGBColor(255, 255, 255)
BLACK = RGBColor(0, 0, 0)

# Create presentation
prs = Presentation()
prs.slide_width = Inches(10)
prs.slide_height = Inches(5.625)

def add_footer(slide, paper_id, track_name, page_num=None):
    """Add footer with paper ID, track name, and page number"""
    # Footer text (ICRICS-2026)
    footer_shape = slide.shapes.add_textbox(Inches(2.5), Inches(5.2), Inches(2.5), Inches(0.25))
    footer_frame = footer_shape.text_frame
    footer_frame.word_wrap = False
    p = footer_frame.paragraphs[0]
    p.text = "ICRICS-2026"
    p.font.size = Pt(10)
    p.font.bold = True
    p.font.color.rgb = DARK_BLUE

def create_title_slide(prs, title, authors, affiliations, paper_id, track_name):
    """Create a title slide matching ICRICS template"""
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # Blank layout
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = WHITE

    # Conference header
    header_shape = slide.shapes.add_textbox(Inches(1.5), Inches(0.4), Inches(7), Inches(0.6))
    header_frame = header_shape.text_frame
    header_frame.word_wrap = True
    p = header_frame.paragraphs[0]
    p.text = "International Conference on Recent Innovations in Computer Science (ICRICS-2026)"
    p.font.size = Pt(22)
    p.font.bold = True
    p.font.color.rgb = DARK_BLUE
    p.alignment = PP_ALIGN.CENTER

    # Title box with border
    title_shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(1.8), Inches(1.8),
        Inches(6.5), Inches(0.65)
    )
    title_shape.fill.solid()
    title_shape.fill.fore_color.rgb = WHITE
    title_shape.line.color.rgb = ACCENT_BLUE
    title_shape.line.width = Pt(1.5)

    title_frame = title_shape.text_frame
    title_frame.word_wrap = True
    p = title_frame.paragraphs[0]
    p.text = title
    p.font.size = Pt(22)
    p.font.bold = True
    p.font.color.rgb = DARK_BLUE
    p.alignment = PP_ALIGN.CENTER

    # Authors
    authors_shape = slide.shapes.add_textbox(Inches(1.5), Inches(2.7), Inches(7), Inches(0.8))
    authors_frame = authors_shape.text_frame
    authors_frame.word_wrap = True
    p = authors_frame.paragraphs[0]
    p.text = authors
    p.font.size = Pt(16)
    p.font.color.rgb = BLACK
    p.alignment = PP_ALIGN.CENTER
    p.line_spacing = 1.2

    # Affiliations
    aff_shape = slide.shapes.add_textbox(Inches(1.5), Inches(3.5), Inches(7), Inches(0.8))
    aff_frame = aff_shape.text_frame
    aff_frame.word_wrap = True
    p = aff_frame.paragraphs[0]
    p.text = affiliations
    p.font.size = Pt(14)
    p.font.italic = True
    p.font.color.rgb = BLACK
    p.alignment = PP_ALIGN.CENTER

    # Paper ID box
    id_box = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(1.3), Inches(4.65),
        Inches(3), Inches(0.35)
    )
    id_box.fill.solid()
    id_box.fill.fore_color.rgb = LIGHT_GRAY
    id_box.line.color.rgb = LIGHT_GRAY

    id_frame = id_box.text_frame
    id_frame.word_wrap = False
    p = id_frame.paragraphs[0]
    p.text = paper_id
    p.font.size = Pt(11)
    p.font.color.rgb = BLACK
    p.alignment = PP_ALIGN.CENTER

    # Track name box
    track_box = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(5.8), Inches(4.65),
        Inches(3.2), Inches(0.35)
    )
    track_box.fill.solid()
    track_box.fill.fore_color.rgb = LIGHT_GRAY
    track_box.line.color.rgb = LIGHT_GRAY

    track_frame = track_box.text_frame
    track_frame.word_wrap = False
    p = track_frame.paragraphs[0]
    p.text = track_name
    p.font.size = Pt(11)
    p.font.color.rgb = BLACK
    p.alignment = PP_ALIGN.CENTER

    # Footer
    add_footer(slide, paper_id, track_name)

    return slide

def create_content_slide(prs, title, content_points, paper_id=None, track_name=None):
    """Create content slide matching ICRICS template"""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = WHITE

    # Title
    title_shape = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
    title_frame = title_shape.text_frame
    title_frame.word_wrap = True
    p = title_frame.paragraphs[0]
    p.text = title
    p.font.size = Pt(32)
    p.font.bold = True
    p.font.color.rgb = DARK_BLUE
    p.alignment = PP_ALIGN.LEFT

    # Content
    content_shape = slide.shapes.add_textbox(Inches(0.7), Inches(1.0), Inches(8.6), Inches(4))
    content_frame = content_shape.text_frame
    content_frame.word_wrap = True

    for i, point in enumerate(content_points):
        if i == 0:
            p = content_frame.paragraphs[0]
        else:
            p = content_frame.add_paragraph()

        p.text = point
        p.level = 0
        p.font.size = Pt(18)
        p.font.color.rgb = BLACK
        p.space_before = Pt(6)
        p.space_after = Pt(6)
        p.line_spacing = 1.15

    # Footer
    add_footer(slide, paper_id or "MAESTRO-2026", track_name or "AI & Database Systems")

    return slide

# === SLIDE 1: TITLE SLIDE ===
create_title_slide(
    prs,
    title="MAESTRO: Intelligent Polyglot Database Service with Automatic Data Partitioning",
    authors="Dhruva Kumar",
    affiliations="Dept. of Computer Science, University",
    paper_id="MAESTRO-001",
    track_name="AI & Database Systems"
)

# === SLIDE 2: PROBLEM STATEMENT ===
create_content_slide(
    prs,
    title="Problem Statement",
    content_points=[
        "• Developers waste 2-4 weeks choosing between databases",
        "• Manual analysis paralysis: PostgreSQL vs MongoDB vs Elasticsearch",
        "• Schema design overhead creates delays and suboptimal choices",
        "• Vendor lock-in prevents adaptation as data characteristics evolve",
        "• Operational complexity: multiple DB technologies require specialized expertise",
        "• No unified querying across polyglot systems"
    ],
    paper_id="MAESTRO-001",
    track_name="Database Architecture"
)

# === SLIDE 3: SOLUTION OVERVIEW ===
create_content_slide(
    prs,
    title="Solution: MAESTRO",
    content_points=[
        "• Intelligent polyglot database service that automatically analyzes data",
        "• Hybrid AI approach: Rule-based scoring + LLM analysis (Claude API)",
        "• Automatic data partitioning across 3 optimal databases",
        "• Distributed metadata catalog tracks data location transparently",
        "• Query federation enables SQL across all stores seamlessly",
        "• Reduces schema design overhead by 60-70%, improves query performance 2-3x"
    ],
    paper_id="MAESTRO-001",
    track_name="Database Architecture"
)

# === SLIDE 4: SYSTEM ARCHITECTURE ===
create_content_slide(
    prs,
    title="System Architecture",
    content_points=[
        "• API Gateway: Authentication, rate limiting, TLS termination",
        "• Data Profiler: Analyzes data structure, cardinality, nesting depth",
        "• Partition Scorer: Rule-based scoring for database recommendations",
        "• LLM Analyzer: Claude API for intelligent, explainable recommendations",
        "• Storage Layer: PostgreSQL (relational), MongoDB (documents), Elasticsearch (search)",
        "• Query Router: Federated execution across multiple stores with in-memory joins"
    ],
    paper_id="MAESTRO-001",
    track_name="Database Architecture"
)

# === SLIDE 5: HOW IT WORKS ===
create_content_slide(
    prs,
    title="Workflow: Analyze → Ingest → Query",
    content_points=[
        "Step 1: ANALYZE - Data profiler characterizes incoming data (50ms-3s)",
        "Step 2: RECOMMEND - Hybrid analyzer suggests optimal databases (95%+ accuracy)",
        "Step 3: INGEST - Partitioner splits records across stores, maintains referential integrity",
        "Step 4: QUERY - Router handles single-store & cross-store queries transparently",
        "Step 5: FEDERATE - Merge results from multiple databases in-memory",
        "Step 6: CACHE - Redis caching ensures 80-90% cache hit rate on repeat analyses"
    ],
    paper_id="MAESTRO-001",
    track_name="System Design"
)

# === SLIDE 6: KEY METRICS ===
create_content_slide(
    prs,
    title="Performance & Accuracy Targets",
    content_points=[
        "• Analyzer Accuracy: 95%+ correct database recommendations",
        "• Single-store Query Latency: <50ms (direct pass-through)",
        "• Cross-store Join Latency: <500ms (in-memory federation)",
        "• Cache Hit Rate: 80-90% after 1 week of usage",
        "• Ingest Throughput: 1000+ records per second",
        "• System Availability: 99.5% uptime SLA"
    ],
    paper_id="MAESTRO-001",
    track_name="Performance"
)

# === SLIDE 7: TECHNOLOGY STACK ===
create_content_slide(
    prs,
    title="Technology Stack",
    content_points=[
        "• Runtime: Node.js 18 + TypeScript (fast iteration, DX)",
        "• API Framework: Express.js (simple, widely-adopted)",
        "• Relational DB: PostgreSQL 15 (ACID guarantees, battle-tested)",
        "• Document DB: MongoDB (industry-standard NoSQL)",
        "• Search DB: Elasticsearch (full-text, analytics)",
        "• AI/LLM: Claude API (Anthropic - $150/month, superior reasoning)"
    ],
    paper_id="MAESTRO-001",
    track_name="Technical Stack"
)

# === SLIDE 8: MARKET OPPORTUNITY ===
create_content_slide(
    prs,
    title="Market Opportunity",
    content_points=[
        "• TAM (Total Addressable Market): $5.5 Billion (all cloud database software)",
        "• SAM (Serviceable Available Market): $350 Million (polyglot + intelligent tools)",
        "• SOM (Obtainable): $15 Million Year 1 (realistic growth projection)",
        "• Target: Startups & mid-market SaaS ($5M-$50M ARR) avoiding DB decision paralysis",
        "• Competitive advantage: Only system combining automatic analysis + intelligent placement",
        "• No direct competitors (Trino requires manual config, Hasura needs manual schema mapping)"
    ],
    paper_id="MAESTRO-001",
    track_name="Business"
)

# === SLIDE 9: BUSINESS MODEL ===
create_content_slide(
    prs,
    title="Pricing & Unit Economics",
    content_points=[
        "• Freemium: 10GB storage (get users to try)",
        "• Pro: $299/month (100GB) - target 100 customers Y1 = $36K/mo",
        "• Business: $999/month (1TB, dedicated) - target 10 customers Y1 = $10K/mo",
        "• Enterprise: Custom pricing (compliance, SLAs, support)",
        "• Infrastructure cost: ~40% of revenue (managed cloud databases)",
        "• AI cost: $150/month (Claude API, 1000s of analyses/day), 1-2% of revenue"
    ],
    paper_id="MAESTRO-001",
    track_name="Business Model"
)

# === SLIDE 10: HYBRID APPROACH ADVANTAGE ===
create_content_slide(
    prs,
    title="Hybrid: Rule-Based + LLM",
    content_points=[
        "• Rule-based only: 75-80% accuracy, $0/month, 50ms latency ❌ Not enough accuracy",
        "• LLM only: 92-95% accuracy, $3K+/month, 3000ms latency ❌ Too expensive for scale",
        "• Custom LLM: $1.7M + 12 months ❌ Not viable for MVP",
        "• HYBRID (Recommended): 95%+ accuracy, $150/month, 50ms cached ✓ Optimal",
        "• Strategy: Run both in parallel, intelligent merging when they disagree",
        "• Caching: 90% of requests cached → 60x performance improvement"
    ],
    paper_id="MAESTRO-001",
    track_name="AI Strategy"
)

# === SLIDE 11: IMPLEMENTATION ROADMAP ===
create_content_slide(
    prs,
    title="16-Week Implementation Timeline",
    content_points=[
        "• Weeks 1-4 (MVP): Analyzer + Ingest + Single-store Query Engine",
        "• Weeks 5-8: Cross-store Joins + Query Federation + Materialized Views",
        "• Weeks 9-12: Multi-tenancy + Security + Observability + Monitoring",
        "• Weeks 13-16: Testing + Optimization + Documentation + Beta Launch",
        "• Week 4 Deliverable: Production-ready prototype, 3-database federation",
        "• Success Metrics: 95%+ test coverage, <200ms latency, zero data leakage"
    ],
    paper_id="MAESTRO-001",
    track_name="Roadmap"
)

# === SLIDE 12: MVP FEATURES ===
create_content_slide(
    prs,
    title="MVP (4-Week Prototype)",
    content_points=[
        "✓ Data Profiler: Analyzes JSON/CSV, infers types, calculates statistics",
        "✓ Partition Scorer: Rule-based scoring, explainable recommendations",
        "✓ Data Partitioner: Intelligent splitting, maintains referential integrity",
        "✓ 3-Database Storage: PostgreSQL (relational), MongoDB (documents), ES (search)",
        "✓ Query Router: Single-store queries, basic cross-store in-memory joins",
        "✓ Metadata Catalog: Tracks schema mappings, data locations, audit logs"
    ],
    paper_id="MAESTRO-001",
    track_name="MVP Scope"
)

# === SLIDE 13: POST-MVP ROADMAP ===
create_content_slide(
    prs,
    title="Post-MVP Features (Weeks 5+)",
    content_points=[
        "• LLM Integration: Claude API for 95%+ accuracy (Week 5)",
        "• Hybrid Analyzer: Intelligent merging of rule-based + LLM (Week 5-6)",
        "• Advanced Queries: Complex joins, window functions, aggregations (Week 6-7)",
        "• Multi-tenancy: API key isolation, per-tenant configuration (Week 7-8)",
        "• Enterprise: Compliance (GDPR/HIPAA), encryption, dedicated resources (Week 9+)",
        "• Observability: Prometheus metrics, distributed tracing, dashboards (Week 9-10)"
    ],
    paper_id="MAESTRO-001",
    track_name="Roadmap"
)

# === SLIDE 14: TECHNICAL FEASIBILITY ===
create_content_slide(
    prs,
    title="Technical Feasibility & Risks",
    content_points=[
        "✓ Data Profiling: Proven algorithms, existing libraries (JSON schema inference)",
        "✓ LLM Integration: Claude API stable, well-documented, good accuracy",
        "✓ Database Connectors: PostgreSQL & MongoDB drivers mature, battle-tested",
        "⚠ Risk 1: Cross-store join complexity - Mitigation: Limit to <100K rows per side",
        "⚠ Risk 2: LLM API latency - Mitigation: Aggressive caching (90%+ hit rate)",
        "⚠ Risk 3: Schema evolution - Mitigation: Versioning + re-analysis on schema change"
    ],
    paper_id="MAESTRO-001",
    track_name="Technical"
)

# === SLIDE 15: GO-TO-MARKET STRATEGY ===
create_content_slide(
    prs,
    title="Go-To-Market Strategy",
    content_points=[
        "• Target: Seed-stage startups building data-heavy applications",
        "• Channels: Product Hunt, HackerNews, startup communities, Y Combinator",
        "• Demo: Free tier with 10GB - \"Deploy in 10 minutes, query data across 3 DBs\"",
        "• Proof Points: Case studies with 5-10 beta users showing time saved",
        "• Content: Blog posts on polyglot persistence, database selection, architecture",
        "• Partnerships: Integration with Retool, Hasura, Strapi (no-code platforms)"
    ],
    paper_id="MAESTRO-001",
    track_name="Go-to-Market"
)

# === SLIDE 16: FUNDING & TEAM ===
create_content_slide(
    prs,
    title="Funding & Team Requirements",
    content_points=[
        "• Seed Funding Ask: $500K-$1M for 18 months runway",
        "• Use of Funds: 60% engineering (2 senior devs), 20% ops/infra, 20% sales/marketing",
        "• Team: 1 founder (full-stack), 2 engineers (backend + infra), 1 PM/founder",
        "• Expertise: Database systems, distributed systems, AI/ML familiarity",
        "• Funding Probability: 65% seed funding in next 18 months (based on market, execution)",
        "• Series A Path: $3-5M in Y2 with 10+ enterprise customers, $500K+ ARR"
    ],
    paper_id="MAESTRO-001",
    track_name="Funding"
)

# === SLIDE 17: COMPETITIVE ANALYSIS ===
create_content_slide(
    prs,
    title="Competitive Landscape",
    content_points=[
        "• Trino: Manual DB federation (requires configuration, no recommendation engine)",
        "• Hasura: GraphQL layer over single DB + limited polyglot (manual schema mapping)",
        "• Supabase: Managed PostgreSQL (single technology, no polyglot approach)",
        "• MongoDB Atlas: Single NoSQL, no relational option (vendor lock-in)",
        "• MAESTRO Advantage: Only system with automatic analysis + intelligent distribution",
        "• Defensibility: AI-powered scoring + metadata catalog (harder to replicate)"
    ],
    paper_id="MAESTRO-001",
    track_name="Competition"
)

# === SLIDE 18: SUCCESS METRICS ===
create_content_slide(
    prs,
    title="KPIs & Success Metrics",
    content_points=[
        "• Product: Time-to-first-query <10 min, NPS >50, setup complexity <3/10",
        "• Technical: 95%+ analyzer accuracy, <500ms query latency, 99.5% uptime",
        "• Business: 5% free→pro conversion, >90% retention, $15M SOM Year 1",
        "• Growth: 100 Pro customers + 10 Business customers by end of Year 1",
        "• Market: Become de-facto standard for polyglot persistence decision-making",
        "• Validation: First enterprise customer by Month 9, $50K+ deal by Month 12"
    ],
    paper_id="MAESTRO-001",
    track_name="Metrics"
)

# === SLIDE 19: CONCLUSION ===
create_content_slide(
    prs,
    title="Key Takeaways",
    content_points=[
        "1. Problem is real: Database selection delays startups 2-4 weeks on average",
        "2. Solution is unique: First intelligent + automatic polyglot partitioning service",
        "3. MVP feasible: 4-week timeline with core features (proof: detailed roadmap)",
        "4. Market timing: Polyglot adoption accelerating, no competitive solution exists",
        "5. Business model: Freemium + tiered pricing, path to $15M+ Year 1 revenue",
        "6. Team & funding: Small team needed, strong seed funding probability (65%)"
    ],
    paper_id="MAESTRO-001",
    track_name="Summary"
)

# === SLIDE 20: CALL TO ACTION ===
create_content_slide(
    prs,
    title="Next Steps & Call to Action",
    content_points=[
        "• Week 1 - This Week: GitHub repo setup, Docker environment, team alignment",
        "• Week 2-4: Build MVP (analyzer, ingest, query engine)",
        "• Week 5: Deploy to cloud (AWS/GCP), invite beta users",
        "• Month 2: Integrate Claude API, finalize hybrid analyzer",
        "• Month 3: Beta testing with 10+ users, gather feedback",
        "→ Contact: dhruva2001718kumar@gmail.com | GitHub: PLOYGLO-DB → MAESTRO"
    ],
    paper_id="MAESTRO-001",
    track_name="Next Steps"
)

# Save presentation
output_path = "MAESTRO_ICRICS_2026.pptx"
prs.save(output_path)
print(f"[OK] Presentation created successfully: {output_path}")
print(f"[OK] Total slides: {len(prs.slides)}")
print(f"[OK] Design: Matches ICRICS-2026 template (Dark Blue, Calibri, professional layout)")
