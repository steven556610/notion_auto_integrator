import argparse
import logging
import os
import subprocess
import sys
import time
import schedule

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def run_daily_task():
    logger.info("Running daily standup task...")
    script_path = os.path.join(os.path.dirname(__file__), "daily_standup.py")
    try:
        subprocess.run([sys.executable, script_path], check=True)
        logger.info("Daily standup task completed successfully.")
    except subprocess.CalledProcessError as e:
        logger.error(f"Error running daily standup task: {e}")


def main(run_time="05:00"):
    logger.info("Starting foreground scheduler. Daily standup task is scheduled at %s.", run_time)
    schedule.every().day.at(run_time).do(run_daily_task)

    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Foreground daily standup scheduler.")
    parser.add_argument("--time", default="05:00", help="Daily run time in HH:MM (24h, default: 05:00)")
    args = parser.parse_args()
    main(run_time=args.time)
