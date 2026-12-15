import os
from app import create_app
if not os.getenv('DATABASE_URL'):
    raise RuntimeError('DATABASE_URL is required for hosted JustLearn.')
app = create_app()
