"""
management command: python manage.py build_baseline --paths C:\\Users C:\\Windows\\System32
Walks all specified paths and stores SHA-256 + metadata as the trusted baseline.
"""
import os
import logging
from django.core.management.base import BaseCommand
from django.utils import timezone
from monitor.models import FileBaseline, WatchedPath
from monitor.ml.feature_extractor import compute_sha256, compute_entropy

logger = logging.getLogger('monitor')


class Command(BaseCommand):
    help = 'Build or refresh the file integrity baseline for watched paths'

    def add_arguments(self, parser):
        parser.add_argument(
            '--paths', nargs='+', type=str,
            help='Paths to baseline (defaults to active WatchedPath entries)',
        )
        parser.add_argument(
            '--clear', action='store_true',
            help='Clear existing baseline before rebuilding',
        )

    def handle(self, *args, **options):
        paths = options['paths']
        if not paths:
            paths = list(WatchedPath.objects.filter(active=True).values_list('path', flat=True))
        if not paths:
            self.stderr.write('No paths specified and no active WatchedPath entries found.')
            return

        if options['clear']:
            count, _ = FileBaseline.objects.all().delete()
            self.stdout.write(f'Cleared {count} baseline records.')

        total = 0
        for watch_path in paths:
            self.stdout.write(f'Scanning {watch_path} …')
            for root, _, files in os.walk(watch_path):
                for fname in files:
                    full_path = os.path.join(root, fname)
                    try:
                        st = os.stat(full_path)
                        sha = compute_sha256(full_path)
                        entropy = compute_entropy(full_path)
                        FileBaseline.objects.update_or_create(
                            file_path=full_path,
                            defaults={
                                'sha256_hash': sha,
                                'file_size': st.st_size,
                                'last_modified': timezone.datetime.fromtimestamp(
                                    st.st_mtime, tz=timezone.utc
                                ),
                                'entropy': entropy,
                            },
                        )
                        total += 1
                    except (OSError, PermissionError) as exc:
                        logger.warning('Skipping %s: %s', full_path, exc)

        self.stdout.write(self.style.SUCCESS(f'Baseline built: {total} files recorded.'))
