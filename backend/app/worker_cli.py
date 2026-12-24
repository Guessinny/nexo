"""Ejecutor CLI del Worker de depuración y multilateración de Nexo.

Uso:
  python -m app.worker_cli                  # Ejecuta 1 ciclo y termina
  python -m app.worker_cli --loop 3600      # Ejecuta cada hora
"""

import argparse
import time

from app.database import Base, SessionLocal, engine
from app.services.worker import purge_old_raw_sightings, run_processing_cycle


def main() -> None:
    parser = argparse.ArgumentParser(description="Worker horario de depuración Nexo")
    parser.add_argument("--window-minutes", type=int, default=5, help="Ventana de agrupación en minutos")
    parser.add_argument("--loop", type=int, default=0, help="Segundos entre ciclos (0 = ejecutar una vez)")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)

    while True:
        with SessionLocal() as db:
            stats = run_processing_cycle(db, window_minutes=args.window_minutes)
            purged = purge_old_raw_sightings(db)
            print(f"[Nexo Worker] {stats} | purgados_ttl={purged}")
        if args.loop <= 0:
            break
        time.sleep(args.loop)


if __name__ == "__main__":
    main()
