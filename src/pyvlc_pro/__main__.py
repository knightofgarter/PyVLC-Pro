"""Allow ``python -m pyvlc_pro`` to start the application."""

from .app.main.main import main

raise SystemExit(main())
