"""
PDF Generator for GuardRail AI Project Documentation
Converts the comprehensive markdown documentation to a professional PDF
"""

import os
from pathlib import Path
from datetime import datetime
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.colors import HexColor, black, white
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, 
    PageBreak, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY, TA_RIGHT
from reportlab.pdfgen import canvas

def create_title_page(story, styles):
    """Create an attractive title page"""
    story.append(Spacer(1, 1.5*inch))
    
    # Shield icon simulation with large text
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=60,
        textColor=HexColor('#1F3A93'),
        spaceAfter=6,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold'
    )
    story.append(Paragraph("🛡️ GuardRail AI", title_style))
    
    story.append(Spacer(1, 0.3*inch))
    
    subtitle_style = ParagraphStyle(
        'Subtitle',
        parent=styles['Heading2'],
        fontSize=24,
        textColor=HexColor('#00D9FF'),
        spaceAfter=12,
        alignment=TA_CENTER,
    )
    story.append(Paragraph("Real-time Multilingual Content Moderation<br/>with Human-in-the-Loop Learning", subtitle_style))
    
    story.append(Spacer(1, 0.8*inch))
    
    # Project info
    info_style = ParagraphStyle(
        'Info',
        parent=styles['Normal'],
        fontSize=12,
        textColor=HexColor('#333333'),
        alignment=TA_CENTER,
        spaceAfter=6,
    )
    story.append(Paragraph(f"<b>Generated:</b> {datetime.now().strftime('%B %d, %Y')}", info_style))
    story.append(Paragraph("<b>Status:</b> Production-Ready Prototype", info_style))
    story.append(Paragraph("<b>Version:</b> 1.0", info_style))
    
    story.append(PageBreak())

def create_toc(story, styles):
    """Create Table of Contents"""
    toc_style = ParagraphStyle(
        'TOC',
        parent=styles['Heading1'],
        fontSize=28,
        textColor=HexColor('#1F3A93'),
        spaceAfter=18,
        fontName='Helvetica-Bold'
    )
    story.append(Paragraph("Table of Contents", toc_style))
    
    toc_items = [
        "1. Executive Summary",
        "2. Problem Statement & Needs",
        "3. Solution Overview",
        "4. Tech Stack",
        "5. Project Structure & Components",
        "6. Key Features & Workflows",
        "7. Implementation Details",
        "8. Deployment Instructions",
        "9. Future Improvements & Roadmap",
        "10. Testing & Validation",
        "11. Compliance & Governance",
        "12. Support & Contact",
        "Appendix A: Quick Reference",
    ]
    
    toc_text_style = ParagraphStyle(
        'TOCItem',
        parent=styles['Normal'],
        fontSize=11,
        textColor=black,
        spaceAfter=8,
        leftIndent=20,
    )
    
    for item in toc_items:
        story.append(Paragraph(item, toc_text_style))
        story.append(Spacer(1, 4))
    
    story.append(PageBreak())

def create_section(story, styles, section_num, title, content):
    """Create a new section with heading and content"""
    heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=HexColor('#1F3A93'),
        spaceAfter=12,
        fontName='Helvetica-Bold',
        borderColor=HexColor('#00D9FF'),
        borderWidth=2,
        borderPadding=8,
    )
    
    story.append(Paragraph(f"{section_num}. {title}", heading_style))
    story.append(Spacer(1, 0.2*inch))
    
    # Add content
    body_style = ParagraphStyle(
        'BodyText',
        parent=styles['Normal'],
        fontSize=11,
        textColor=HexColor('#333333'),
        alignment=TA_JUSTIFY,
        spaceAfter=12,
        leading=14,
    )
    
    # Split content into paragraphs
    paragraphs = content.strip().split('\n\n')
    for para in paragraphs:
        if para.strip():
            # Clean and format
            para_text = para.strip().replace('\n', ' ')
            story.append(Paragraph(para_text, body_style))
    
    story.append(Spacer(1, 0.3*inch))

def create_feature_table(story, styles):
    """Create the features table"""
    heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=HexColor('#1F3A93'),
        fontName='Helvetica-Bold',
    )
    
    story.append(Paragraph("What It Does (Feature Table)", heading_style))
    story.append(Spacer(1, 0.1*inch))
    
    # Create feature table
    data = [
        ['Feature', 'Capability'],
        ['Multilingual Detection', 'XLM-RoBERTa covers 100+ languages and regional colloquialisms'],
        ['Context-Aware Nuance', 'Identifies counter-speech, quoting, and educational framing to avoid false positives'],
        ['Behavioral Nudge', 'Intercepts flagged messages pre-post with an explainable AI modal — users can still override'],
        ['Moderator Queue', 'Human-in-the-loop review UI; decisions feed the retraining pipeline'],
        ['Analytics Dashboard', 'KPI metrics, decision breakdown, and 7-day volume trend'],
        ['PII Scrubbing', 'Emails, phone numbers, card numbers and SSNs are stripped before storage'],
        ['Audit Trail', 'Every interaction — allowed and flagged — is logged with full context'],
    ]
    
    table = Table(data, colWidths=[1.8*inch, 3.7*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), HexColor('#1F3A93')),
        ('TEXTCOLOR', (0, 0), (-1, 0), white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 11),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), HexColor('#F5F7F9')),
        ('GRID', (0, 0), (-1, -1), 1, HexColor('#CCCCCC')),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, HexColor('#F5F7F9')]),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    
    story.append(table)
    story.append(Spacer(1, 0.3*inch))

def create_tech_stack_table(story, styles):
    """Create technology stack table"""
    heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=HexColor('#1F3A93'),
        fontName='Helvetica-Bold',
    )
    
    story.append(Paragraph("Technology Stack Summary", heading_style))
    story.append(Spacer(1, 0.1*inch))
    
    data = [
        ['Category', 'Technologies'],
        ['Backend & ML', 'Python 3.10+, Streamlit, Transformers, PyTorch 2.2.0+, LoRA (PEFT)'],
        ['Model', 'XLM-RoBERTa (unitary/multilingual-toxic-xlm-roberta) - 560M params'],
        ['Database', 'SQLite 3 with WAL mode, Pandas 2.1.0+'],
        ['Fine-tuning', 'LoRA (Parameter-Efficient), Accelerate, HuggingFace Datasets'],
        ['Experiment Tracking', 'MLflow 2.12.0+'],
        ['Deployment', 'Docker, Docker Compose, Kubernetes (roadmap)'],
        ['Utilities', 'httpx, coloredlogs, Integrated Gradients (XAI)'],
    ]
    
    table = Table(data, colWidths=[1.5*inch, 4*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), HexColor('#00D9FF')),
        ('TEXTCOLOR', (0, 0), (-1, 0), HexColor('#1F3A93')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), HexColor('#F5F7F9')),
        ('GRID', (0, 0), (-1, -1), 1, HexColor('#CCCCCC')),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, HexColor('#F5F7F9')]),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    
    story.append(table)
    story.append(Spacer(1, 0.3*inch))

def generate_pdf():
    """Generate the complete PDF document"""
    
    # File paths
    root_dir = Path(__file__).parent
    output_file = root_dir / "GuardRail_AI_Project_Documentation.pdf"
    
    # Create PDF
    doc = SimpleDocTemplate(
        str(output_file),
        pagesize=letter,
        rightMargin=0.75*inch,
        leftMargin=0.75*inch,
        topMargin=0.75*inch,
        bottomMargin=0.75*inch,
        title="GuardRail AI - Project Documentation",
        author="GuardRail AI Team",
        subject="Complete Project Documentation",
        keywords="AI, Content Moderation, Machine Learning, Toxicity Detection"
    )
    
    # Container for PDF elements
    story = []
    styles = getSampleStyleSheet()
    
    # Create custom styles
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=11,
        textColor=HexColor('#333333'),
        alignment=TA_JUSTIFY,
        spaceAfter=12,
    )
    
    # Add pages
    create_title_page(story, styles)
    create_toc(story, styles)
    
    # Executive Summary
    create_section(story, styles, "1", "Executive Summary",
        """GuardRail AI is a comprehensive real-time content moderation system that combines 
        machine learning toxicity detection with human-in-the-loop decision-making. The system 
        detects harmful content across 100+ languages while minimizing false positives through 
        context-aware nuance detection. It features a moderator queue for human review, an 
        analytics dashboard for monitoring, and an automated retraining pipeline powered by LoRA 
        fine-tuning.
        
        Key Innovation: Context-aware nuance detection that understands counter-speech, quoting, 
        educational framing, and regional colloquialisms across multiple languages.""")
    
    # Problem Statement
    create_section(story, styles, "2", "Problem Statement & Needs",
        """The Problem: Manual moderation cannot handle millions of daily posts. Harmful content 
        needs to be detected in milliseconds, not hours. AI models produce false positives on quotes, 
        research content, and counter-speech. Monolingual systems miss toxicity in regional languages. 
        There is no mechanism to learn from moderator decisions.
        
        Project Needs: Real-time detection (<1 second), multilingual support (100+ languages), 
        context awareness to reduce false positives, human oversight for edge cases, continuous 
        learning from moderator feedback, compliance with audit requirements, and comprehensive 
        observability through analytics.""")
    
    # Add feature table
    create_feature_table(story, styles)
    
    # Solution Overview
    create_section(story, styles, "3", "Solution Overview",
        """GuardRail AI combines state-of-the-art NLP with human oversight and continuous 
        learning. The system uses XLM-RoBERTa (a 560M parameter multilingual transformer) for 
        toxicity detection, enhanced with multilingual nuance filters for context awareness. 
        A moderator queue enables human review of edge cases, and detected labels automatically 
        trigger LoRA fine-tuning when thresholds are met. Everything is logged with full context 
        for audit compliance.""")
    
    # Tech Stack
    create_section(story, styles, "4", "Tech Stack",
        """Backend & ML: Python 3.10+, Streamlit, Transformers, PyTorch 2.2.0+, LoRA (PEFT), 
        Accelerate for multi-GPU. Database: SQLite with WAL mode for concurrent reads, or PostgreSQL 
        in production. DevOps: Docker, Docker Compose, with Kubernetes roadmap. Utilities: 
        HuggingFace Datasets, MLflow for experiment tracking, httpx for async HTTP.""")
    
    # Add tech stack table
    create_tech_stack_table(story, styles)
    
    # Project Structure
    create_section(story, styles, "5", "Project Structure",
        """The project is organized into clear modules: app.py (Streamlit UI), src/inference.py 
        (ModerationEngine), src/nuance.py (multilingual context awareness), src/database.py 
        (persistence layer), src/training.py (LoRA fine-tuning), src/reflection.py (XAI), and 
        src/utils.py (utilities). Data is stored in SQLite with schema defined in data/schema.sql. 
        Services are containerized with Docker and orchestrated via docker-compose.yml.""")
    
    # Key Features
    create_section(story, styles, "6", "Key Features & Workflows",
        """Real-Time Moderation: User posts are validated for PII, run through XLM-RoBERTa 
        inference, checked against nuance filters, and logged. Human-in-the-Loop: Moderators 
        review flagged content with XAI explanations and confirm/reject labels. Auto-Retraining: 
        When 100+ labels accumulate, LoRA fine-tuning is triggered automatically. Analytics: 
        Dashboard shows KPIs (total posts, flagged count, FP rate), trends, and retraining 
        readiness.""")
    
    # Implementation
    create_section(story, styles, "7", "Implementation Highlights",
        """Configuration via environment variables (GUARDRAIL_THRESHOLD, GUARDRAIL_RETRAIN_MIN_SAMPLES, etc). 
        Database schema with indexes for fast queries. Model loading with caching (@st.cache_resource). 
        Nuance detection in 10+ languages (English, Hindi, Hinglish, Arabic, Spanish, French, German, 
        Portuguese, Urdu, etc.). LoRA fine-tuning with rank=8, alpha=16 for parameter efficiency. 
        MLflow tracking for experiment management.""")
    
    # Deployment
    create_section(story, styles, "8", "Deployment",
        """Local Development: Clone repo, create venv, install requirements, run streamlit run app.py. 
        Docker: docker-compose up --build (includes model caching, auto-created database). 
        Production: Upgrade to PostgreSQL, add Redis for sessions, enable HTTPS/TLS, setup 
        Kubernetes with Triton Inference Server for GPU batching and sub-50ms latency.""")
    
    # Roadmap
    create_section(story, styles, "9", "Future Improvements & Roadmap",
        """Phase 1 (Q3 2026): Production hardening with PostgreSQL, Redis, authentication, 
        monitoring. Phase 2 (Q4 2026): Vector embeddings for semantic context, deep conversation 
        history. Phase 3 (Q1 2027): Integrated Gradients for token-level XAI, multi-task learning, 
        active learning. Phase 4 (Q2 2027): Kafka event streaming, Triton Inference Server, 
        Kubernetes deployment, disaster recovery.""")
    
    # Add page break before appendix
    story.append(PageBreak())
    
    # Quick Reference
    create_section(story, styles, "Appendix A", "Quick Reference",
        """Key Commands: streamlit run app.py (local), docker-compose up --build (Docker). 
        Configuration: GUARDRAIL_THRESHOLD=0.65 (toxicity threshold), 
        GUARDRAIL_RETRAIN_MIN_SAMPLES=100 (retraining trigger). 
        Key Files: app.py (UI), src/inference.py (model), src/training.py (retraining), 
        data/schema.sql (database schema). Useful Queries: Count labelled samples, 
        calculate false positive rate, query hourly volume trends.""")
    
    # Build PDF
    doc.build(story)
    
    print(f"✅ PDF generated successfully: {output_file}")
    print(f"📊 File size: {output_file.stat().st_size / 1024:.1f} KB")
    return str(output_file)

if __name__ == "__main__":
    pdf_path = generate_pdf()
    print(f"\n📄 Open the PDF at: {pdf_path}")
