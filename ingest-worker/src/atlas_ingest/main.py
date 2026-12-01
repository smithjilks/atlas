"""Worker entry point. The Kafka consumer loop is added on Day 3."""

import logging

from atlas_ingest.config import Settings, get_settings

logger = logging.getLogger(__name__)


def main(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)
    logger.info("%s started (environment=%s)", settings.service_name, settings.environment)


if __name__ == "__main__":
    main()
