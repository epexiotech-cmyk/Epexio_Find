"""
Main CLI Pipeline Orchestrator for Epexio Lead Scraper & Qualification Engine
Integrates Modules 1 to 5 into an end-to-end resilient scraping workflow.
"""
import sys
import os
import argparse
import logging
from typing import List, Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from config import TRACKS, DEFAULT_EXPORT_CSV, DEFAULT_DB_PATH
from target_generator import TargetGenerator
from maps_crawler import MapsCrawler
from social_finder import SocialFinder
from export_handler import ExportHandler

console = Console()

def setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    )

def run_pipeline(
    track: str,
    state: Optional[str] = None,
    district: Optional[str] = None,
    pincodes: Optional[List[int]] = None,
    limit_pincodes: Optional[int] = 5,
    max_leads_per_task: int = 8,
    headless: bool = True,
    enrich_social: bool = True,
    csv_dataset: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH,
    export_csv: str = DEFAULT_EXPORT_CSV
):
    console.print(Panel.fit(
        f"[bold cyan]Epexio Lead Scraper & Qualification Engine[/bold cyan]\n"
        f"[green]Target Track:[/green] {track} ({TRACKS[track]['track_name']})\n"
        f"[yellow]Filter Criteria:[/yellow] State={state or 'All'}, District={district or 'All'}, Pincodes={pincodes or 'All'}\n"
        f"[magenta]Headless:[/magenta] {headless} | [magenta]Social Enrichment:[/magenta] {enrich_social}",
        border_style="cyan"
    ))

    # Initialize Modules
    target_gen = TargetGenerator(csv_path=csv_dataset)
    export_handler = ExportHandler(db_path=db_path)
    social_finder = SocialFinder() if enrich_social else None
    crawler = MapsCrawler(headless=headless)

    # Step 1: Generate Target Queue
    with console.status("[bold green]Loading postal dataset & computing centroid coordinates..."):
        tasks = target_gen.get_target_queue(
            track=track,
            state=state,
            district=district,
            pincodes=pincodes,
            limit_pincodes=limit_pincodes
        )

    if not tasks:
        console.print("[bold red]No matching pincodes or target tasks found for given filters![/bold red]")
        return

    console.print(f"[bold green]✔[/bold green] Prepared [bold yellow]{len(tasks)}[/bold yellow] search query tasks across targeted pincodes.")

    total_leads_saved = 0
    total_skipped_duplicates = 0

    try:
        for idx, task in enumerate(tasks, start=1):
            # Checkpoint & Resume check
            if export_handler.is_checkpoint_completed(task.pincode, task.track, task.keyword):
                console.print(f"[{idx}/{len(tasks)}] [dim]Skipping completed checkpoint: {task.pincode} - {task.keyword}[/dim]")
                continue

            console.print(f"\n[{idx}/{len(tasks)}] [bold blue]Processing:[/bold blue] Pincode [cyan]{task.pincode}[/cyan] ({task.district}, {task.state}) | Query: [yellow]'{task.keyword}'[/yellow]")

            # Step 2: Scrape Google Maps with Strict Filter Gatekeeper
            raw_leads = crawler.crawl_task(
                maps_search_url=task.maps_search_url,
                track=task.track,
                pincode=task.pincode,
                district=task.district,
                state=task.state,
                max_results_per_query=max_leads_per_task
            )

            task_saved = 0
            for lead in raw_leads:
                # Step 4: Secondary OSINT Social Enrichment
                if enrich_social and social_finder:
                    try:
                        social_info = social_finder.harvest(lead["business_name"], lead["district"])
                        lead["instagram_handle"] = social_info["instagram_handle"]
                        lead["facebook_url"] = social_info["facebook_url"]
                        lead["email"] = social_info["email"]
                    except Exception as err:
                        logging.debug(f"Social finder error for {lead['business_name']}: {err}")

                # Step 5: Save to SQLite & Deduplicate
                saved = export_handler.save_lead(lead)
                if saved:
                    task_saved += 1
                    total_leads_saved += 1
                    console.print(
                        f"   [green]+ Lead Qualified:[/green] [bold]{lead['business_name']}[/bold] "
                        f"| Mobile: [cyan]{lead['mobile_clean'] or 'Landline'}[/cyan] "
                        f"| WA: [link={lead['whatsapp_link']}]{lead['whatsapp_link']}[/link] "
                        f"| Rating: {lead['rating']}★ ({lead['review_count']})"
                    )
                else:
                    total_skipped_duplicates += 1

            # Record completed checkpoint
            export_handler.record_checkpoint(task.pincode, task.track, task.keyword, leads_found=task_saved)

    except KeyboardInterrupt:
        console.print("\n[yellow]Execution paused by user. Progress has been safely saved in database.[/yellow]")
    finally:
        crawler.stop()

    # Step 6: Export Results to CSV
    exported_count = export_handler.export_to_csv(export_csv, track_filter=track)
    total_in_db = export_handler.get_lead_count(track=track)

    # Print Summary Table
    table = Table(title="Lead Generation Campaign Summary", show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="dim")
    table.add_column("Value", justify="right")
    table.add_row("Campaign Track", track)
    table.add_row("New Qualified Leads Saved", str(total_leads_saved))
    table.add_row("Skipped (Duplicates/Existing)", str(total_skipped_duplicates))
    table.add_row("Total Verified Leads in DB", str(total_in_db))
    table.add_row("Exported CSV File", export_csv)
    table.add_row("SQLite Database", db_path)
    console.print("\n", table)

def main():
    parser = argparse.ArgumentParser(
        description="Epexio Local Business B2B Lead Scraper & Qualification Engine",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    parser.add_argument(
        "--track",
        type=str,
        default="WEB_DEV",
        choices=["WEB_DEV", "ECOMM_APP", "DIGITAL_MKTG"],
        help="Service Track code to execute"
    )
    parser.add_argument("--state", type=str, default=None, help="Filter by State (e.g. Maharashtra, Gujarat)")
    parser.add_argument("--district", type=str, default=None, help="Filter by District (e.g. Pune, Surat, Bengaluru)")
    parser.add_argument("--pincode", type=str, default=None, help="Specific pincode or comma-separated pincodes")
    parser.add_argument("--limit-pincodes", type=int, default=3, help="Max unique pincodes to process in this run")
    parser.add_argument("--max-leads", type=int, default=6, help="Max leads to extract per keyword query")
    parser.add_argument("--no-headless", action="store_true", help="Run browser in visible mode (default: headless)")
    parser.add_argument("--skip-social", action="store_true", help="Skip secondary OSINT social / email lookup for faster crawl")
    parser.add_argument("--csv-dataset", type=str, default=None, help="Path to postal dataset CSV file")
    parser.add_argument("--db-path", type=str, default=DEFAULT_DB_PATH, help="Path to SQLite database")
    parser.add_argument("--export-csv", type=str, default=DEFAULT_EXPORT_CSV, help="Output export CSV path")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose debug logging")

    args = parser.parse_args()
    setup_logging(args.verbose)

    pincodes_list = None
    if args.pincode:
        try:
            pincodes_list = [int(p.strip()) for p in args.pincode.split(",") if p.strip()]
        except ValueError:
            console.print("[bold red]Error: Pincodes must be valid integers![/bold red]")
            sys.exit(1)

    run_pipeline(
        track=args.track,
        state=args.state,
        district=args.district,
        pincodes=pincodes_list,
        limit_pincodes=args.limit_pincodes,
        max_leads_per_task=args.max_leads,
        headless=not args.no_headless,
        enrich_social=not args.skip_social,
        csv_dataset=args.csv_dataset,
        db_path=args.db_path,
        export_csv=args.export_csv
    )

if __name__ == "__main__":
    main()
