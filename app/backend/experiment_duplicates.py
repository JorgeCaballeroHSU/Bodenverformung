"""Read-only duplicate detection for completed deformation experiments.

2026-12-15: Uses existing prediction_experiments, experiment_features and
features tables. No schema changes, inserts, updates, or deletions.
Only experiments with valid stored evaluation metrics and complete feature-role
metadata can match. Historical feature order is not stored; feature groups are
compared as sets. Split proportions are read from experiment_config JSON.
"""
import json
import math
from database.database import Database


def _equal_number(left, right):
    try:
        a, b = float(left), float(right)
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-12)
    except (ValueError, TypeError):
        return False


def find_completed_duplicate(config, combination):
    """Return matching experiment ID, or None. Raise if the lookup fails."""
    lookback, horizon, epochs, batch_size, learning_rate, dropout, units = combination
    db = Database()
    try:
        db.openConnection()
        if db.conn is None:
            raise RuntimeError('Research database connection failed')
        # Use the connection directly: Database.fetchInfo() swallows SQL errors.
        candidates = db.conn.execute('''
            SELECT id, experiment_config, prediction_target, learning_rate,
                   dropout, mae, rmse
            FROM prediction_experiments
            WHERE model_type=? AND prediction_horizon=? AND lookback_steps=?
              AND epochs=? AND batch_size=? AND units=?
              AND mae IS NOT NULL AND rmse IS NOT NULL
        ''', (config.model, horizon, lookback, epochs, batch_size, units)).fetchall()
        for row in candidates:
            if not (_equal_number(row['learning_rate'], learning_rate)
                    and _equal_number(row['dropout'], dropout)):
                continue
            if row['prediction_target'] != ','.join(config.targets):
                continue
            try:
                saved = json.loads(row['experiment_config'] or '{}')
            except (TypeError, ValueError):
                continue
            if not isinstance(saved, dict):
                continue
            if not all(_equal_number(saved.get(key), getattr(config, key))
                       for key in ('train_split', 'validation_split', 'test_split')):
                continue
            feature_rows = db.conn.execute('''
                SELECT f.feature_name, ef.feature_role
                FROM experiment_features ef
                JOIN features f ON f.id=ef.feature_id
                WHERE ef.experiment_id=?
            ''', (row['id'],)).fetchall()
            expected = ({(name, 'timeseries_input') for name in config.inputs}
                        | {(name, 'static_input') for name in config.static_inputs}
                        | {(name, 'target') for name in config.targets})
            actual = {(r['feature_name'], r['feature_role']) for r in feature_rows}
            if actual == expected:
                return row['id']
        return None
    finally:
        db.closeConnection()
