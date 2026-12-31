# Professional Data Analysis

An AI-powered skill designed to analyze different types of datasets, extract meaningful insights, identify patterns, and support better decision-making.

It uses a dynamic multi-agent architecture to analyze multiple datasets independently, perform descriptive, diagnostic, predictive, and prescriptive analysis, and generate clear reports, visualizations, and actionable recommendations.

The skill adapts to different data structures and domains, with a focus on accuracy, data quality, and evidence-based results.

**The goal is to turn raw data into meaningful insights that help users understand their data and make better decisions.**

## Analysis dashboard

Every dataset gets one offline page with all results visible at once, and a sidebar to move between sections:

- **Overview**: size, data types, missing values, duplicates, quality score and key figures
- **Descriptive, Diagnostic, Predictive and Prescriptive Analysis**: what happened, why, what may come next, and what to do, each with findings, charts and tables
- **Ranking & Performance**: groups, records and model features, with the rule behind each ranking
- **Data Quality**: problems per column and what cleaning changed
- **AI Insights**: calculated findings kept apart from AI interpretation, with links to the evidence
- **Export**: tables as CSV, charts as SVG or PNG, all results as JSON, and print to PDF

Charts are chosen to suit the data. When an analysis is not possible, the page says why and shows no made-up result.

## CRM analysis

Give the skill your CRM files (separate tables or one flat table, as CSV, Excel or SPSS). It recognises leads, opportunities, customers, activities, quotations, sales, subscriptions and support requests, links them, and asks about unclear columns only.

- **KPIs** with their formula, the records behind them and what was left out
- **Four analyses**: what happened, why, what may happen next and what to do
- **AI Insights**, each with its evidence and how certain it is
- **Statistics & Rankings**: highest and lowest groups, records and periods, comparisons against the average, and how places change over time
- **An offline dashboard** with eight main pages (Overview Dashboard, Lead, Opportunity, Customer, Activities and Sales Analytics, Statistics & Rankings, AI Insights), shared filters, click-through to records, a report builder, saved layouts, comparisons, data quality and history
- **Export** to PDF, Excel, CSV and images

Missing values are shown as `Missed`. They are never guessed, filled in or counted as zero.
