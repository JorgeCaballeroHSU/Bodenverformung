# Deformation Prediction

**Benchmark-based forecasting of soil deformation from laboratory time series**

Research software developed at the Department of Geotechnics,
Helmut-Schmidt-Universität / Universität der Bundeswehr Hamburg.

- **Research associate:** Jorge Enrique Caballero Castillo
- **Supervisor:** Prof. Dr.-Ing. habil. Sascha Henke
- **Documentation date:** 15 December 2026

> **Project status:** Research application under development. This README documents the available application design and observed interfaces. It is not a certification that every feature has been tested in the current checkout.

## 1. Research objective

The project investigates whether recurrent and sequence-based neural networks can forecast deformation-related laboratory measurements more accurately than transparent forecasting baselines. The emphasis is on genuine out-of-sample predictive value rather than fitting smooth stress-strain curves.

Research questions include:

1. Do neural models outperform persistence, moving-average and linear-trend baselines?
2. How does performance change with the number of observed steps (**lookback**) and the number of steps forecast (**horizon**)?
3. Which historical measurements and static specimen properties contribute useful predictive information?
4. Does forecasting performance deteriorate during abrupt changes or accelerating deformation?
5. Are conclusions robust across independent laboratory tests rather than overlapping windows from the same test?

A previously discussed research dataset contained 261 uniaxial compression tests and more than 1.2 million measurements. These figures describe a research snapshot, not a guarantee of the contents of a fresh installation.

## 2. Application overview

The web application has three main modules:

- **Database:** Import laboratory files, detect previously imported files, inspect database summaries and measurement plots.
- **Training:** Select predictors and targets, configure model and forecasting parameters, submit experiment grids to a persistent queue, and compare results with naive benchmarks.
- **Prediction:** Intended to apply trained models to new laboratory measurements. Confirm end-to-end behavior against the current implementation.

The backend uses Python, FastAPI, TensorFlow, pandas, NumPy, scikit-learn and SQLite. The frontend uses HTML, CSS and JavaScript, with Plotly for interactive results. The application has been operated under Windows with WSL and an NVIDIA GPU.

## 3. Repository layout

The following layout is indicative and may change:

```text
Bodenverformung/
└── app/
    ├── backend/
    │   ├── main.py
    │   ├── training_queue.py
    │   ├── experiment_duplicates.py
    │   ├── training_orders.sqlite3
    │   ├── training_worker.log
    │   ├── training_worker.lock
    │   ├── api/
    │   ├── database/
    │   │   └── database.py
    │   ├── models/
    │   │   ├── models.py
    │   │   └── naive.py
    │   ├── services/
    │   │   ├── auxiliary.py
    │   │   ├── Importer.py
    │   │   └── Parsers.py
    │   └── storage/
    │       └── database.db
    └── frontend/
        ├── index.html
        ├── database.html
        ├── training.html
        ├── prediction.html
        ├── javascript/
        │   ├── script-db.js
        │   ├── script-training.js
        │   └── script.js
        └── style/
            ├── style-db.css
            ├── style-training.css
            └── style.css
```

## 4. Methodological design

- **Unit of independence:** Physical compression test (`test_id`), not individual measurement or overlapping window.
- **Partitioning:** Assign complete `test_id` groups to training, validation and test subsets. Generate temporal windows separately within each subset.
- **Scaling:** Fit `StandardScaler` only on training data, then reuse the fitted transform on validation and test data.
- **Lookback:** Number of preceding time steps supplied as model input.
- **Forecast horizon:** Number of future steps to be predicted.
- **Evaluation:** Compare learned models against naive benchmarks on held-out tests. Metrics can be computed per physical test and averaged across tests so that longer tests do not dominate by having more windows.

Previously discussed experimental values include lookbacks of 5, 25, 50 and 150 steps and horizons of 1, 10, 25 and 100 steps. These are research design descriptions, not a guarantee that every combination has been executed in the current database.

## 5. Forecasting models and benchmarks

The project investigates recurrent models including LSTM and GRU variants. The exact set of implemented architecture classes must be confirmed against `app/backend/models/models.py` and the training configuration.

Three baseline families are available:

1. **Persistence:** Forecast the latest observed value.
2. **Moving average:** Forecast from recent observations.
3. **Linear trend:** Extrapolate a fitted local trend.

The exact baseline windowing and multi-step behavior should be verified in source before reproducing published results.

## 6. Metrics

- **MAE:** Mean absolute error, in the original target units after inverse transformation.
- **RMSE:** Root mean squared error, in the original target units after inverse transformation.
- **R²:** Dimensionless coefficient of determination. Its aggregation across tests requires care, especially for near-constant targets.

For example, if the target is `force_kn`, MAE and RMSE are in kN. Do not compare errors across targets with different units as though they were directly equivalent.

## 7. Local setup

### Windows / WSL2

From Windows PowerShell, start Ubuntu:

```powershell
wsl -d Ubuntu
```

Inside the Linux shell:

```bash
cd /home/Bodenverformung/app/backend
source /home/computer_vision/.venv/bin/activate
python -m uvicorn main:app --host 127.0.0.1 --port 5001 --reload
```

Open `http://localhost:5001` in a browser and stop the server with `Ctrl+C`.

The virtual environment path above is an environment-specific example. Confirm that it exists and contains the project's dependencies. For a separate local port:

```bash
python -m uvicorn main:app --host 127.0.0.1 --port 5000 --reload
```

To listen on a trusted local network:

```bash
python -m uvicorn main:app --host 0.0.0.0 --port 5000 --reload
```

Binding to `127.0.0.1` limits listening to localhost. WSL networking and Windows Firewall may need additional configuration before another computer can connect. Do not expose development mode or research data to untrusted networks. Avoid `--reload` for stable long-running operation.

### Dependencies

The exact dependency versions have not been verified from a checked-in requirements file or lockfile. The known stack includes FastAPI/Uvicorn, SQLite, scikit-learn, NumPy, pandas and TensorFlow/Keras.

Recommended setup:

1. Install Windows Subsystem for Linux and Ubuntu if working from Windows.
2. Install a compatible Python version and create a project-specific virtual environment.
3. Install dependencies from the repository manifest.
4. Verify GPU visibility with `nvidia-smi` if GPU training is required.
5. Verify all configured data, model and database paths.
6. Start the backend and submit a short test experiment.

## 8. Training workflow

1. Import or select the laboratory dataset.
2. Define input time-series variables, optional static features and prediction targets.
3. Configure model architecture, lookback, horizon, epochs, batch size, learning rate, dropout and hidden units.
4. Select train, validation and test proportions while keeping each `test_id` entirely within one partition.
5. Fit preprocessing only on training data and construct temporal windows without crossing test boundaries.
6. Train on the training partition and use validation data for model development and checkpoint selection where implemented.
7. Evaluate on held-out physical tests, including the naive baselines.
8. Save configuration, feature associations, evaluation results and experiment identifiers to the database.

## 9. Sequential training queue

The application uses a background training queue to process orders independently of browser requests. A queue entry may have one of the following statuses:

- `pending`
- `running`
- `completed`
- `failed`
- `interrupted`

The frontend polls `/api/training-orders` every five seconds. Repeated HTTP 200 responses are normal polling activity, not additional training submissions.

A duplicate-check module named `experiment_duplicates.py` is intended to avoid rerunning equivalent completed configurations. The intended comparison includes model, lookback, horizon, epochs, batch size, learning rate, dropout, units, features and dataset split percentages. It should not skip failed or incomplete experiments.

## 10. Monitoring training

From a second WSL terminal:

```bash
cd /home/Bodenverformung/app/backend
tail -f training_worker.log
```

Check the worker process:

```bash
ps aux | grep '[t]raining_queue.py'
```

If the queue database and SQLite CLI are available:

```bash
sqlite3 training_orders.sqlite3 \
  'SELECT id, model, status, started_at, finished_at
   FROM training_orders
   ORDER BY id DESC
   LIMIT 10;'
```

Column names reflect the discussed implementation; verify the actual schema if the query fails. A quiet log may reflect buffered output rather than a stalled job.

### GPU monitoring

```bash
watch -n 1 nvidia-smi
```

Or:

```bash
nvidia-smi \
  --query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw \
  --format=csv \
  -l 1
```

GPU utilization does not by itself establish a bottleneck. Data preparation, data transfer, batch size and network size can limit GPU activity. Increasing batch size changes an experimental hyperparameter and should not be done silently mid-comparison.

The Deformation training queue does not automatically coordinate with other applications that may use the same physical GPU. Avoid simultaneous GPU-intensive training unless VRAM and throughput are explicitly managed.

## 11. Reproducibility

For each experiment, preserve at least:

- Dataset version and complete physical `test_id` partition assignments.
- Selected time-series, static and target features, including roles and ordering.
- Model architecture and all hyperparameters.
- Lookback, horizon, sequence-generation definition and target units.
- Random seeds, software versions and preprocessing/scaler parameters.
- Training history, checkpoints and completed/failed status.
- Per-test and aggregate metrics for the model and all baselines.

The database's `experiment_config` JSON has previously stored split fractions, lookback, horizon and hyperparameters. Verify whether all provenance fields above are actually persisted.

## 12. Interpreting preliminary results

Earlier partial LSTM results showed that simple baselines were often competitive or better in MAE and RMSE, particularly at short horizons. A possible LSTM improvement when the horizon exceeds the lookback was discussed, but the evidence was preliminary and should not be generalized to all recurrent architectures.

R² may tell a different story from absolute-error metrics. Final claims require complete runs and evaluation of the same targets, splits and metrics.

## 13. Troubleshooting

- **`source` is not recognized:** You are likely still in Windows PowerShell. Run `wsl -d Ubuntu` first.
- **Windows says Python is not installed:** Run the application from the WSL Linux shell and activate its Python environment.
- **Port already in use:** Choose another port, such as 5001. Port selection does not isolate GPU resources.
- **Other computers cannot connect:** Check WSL network mode, Windows Firewall, address binding and trusted-network access.
- **Training status is not visible in the Uvicorn terminal:** Inspect the separate worker log, process and SQLite queue status.
- **Repeated HTTP 200 logs:** The browser is polling `/api/training-orders` while the training page is open.
- **Low GPU utilization:** Inspect memory, CPU and workload before modifying scientific hyperparameters.
- **Repeated experiments:** Check whether duplicate detection is deployed and whether completed experiments have complete feature associations.
- **Interrupted overnight runs:** Disable desktop sleep, consider Windows restart behavior and confirm that the queue worker continues independently of the browser.

## 14. Verification checklist before publication

- Confirm the exact current directory tree and application entrypoint.
- Confirm installation instructions and pinned dependency versions.
- Confirm all model class names and implementation details.
- Confirm the exact dataset inclusion and exclusion rules.
- Confirm feature names, units, target transformations and sequence/horizon semantics.
- Confirm the split algorithm, seeds and per-test metric aggregation.
- Confirm worker startup, shutdown and recovery behavior.
- Confirm queue database schema, frontend polling interval and API paths.
- Confirm whether duplicate detection is deployed and tested.
- Confirm how checkpoints, scalers and training histories are saved.
- Add repository URL, license, maintainers and citation instructions if applicable.

## 15. Project context

The project develops geotechnical research software for soil deformation forecasting at Helmut-Schmidt-Universität / Universität der Bundeswehr Hamburg. The scientific focus is a benchmark-based investigation of recurrent neural networks against simple forecasts, not an assumption that deep learning must outperform simpler methods.
