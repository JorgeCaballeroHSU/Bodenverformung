# imports required libraries
from database.database import Database
import json
from datetime import datetime
import pandas as pd
import numpy as np
from models.naive import *
from sklearn.metrics import (mean_absolute_error, mean_squared_error, r2_score)

# Defines the models that can be used for training
from models.models import (LSTMForecaster, StackedLSTMForecaster, BiLSTMForecaster, EncoderDecoderLSTMForecaster,
                           Seq2SeqAttentionLSTMForecaster, CNNLSTMForecaster, GRUForecaster, DeepARForecaster, TFTForecaster)

##### AUXILIARY FUNCTIONS FOR TRAINING PAGE #####

# dataset loader
def fetch_training_data():
    """
        Fetches training data from the database, joining measurements, tests, and samples tables.
        Returns a list of dictionaries containing the relevant data for training.
        Each dictionary represents a row of data with keys corresponding to column names.
        The data is ordered by test_id and time_s to ensure proper sequencing for time series analysis
    """

    # initializes a Database object to handle database operations
    db = Database()
    
    # opens a connection to the database and fetches the training data using a SQL query, ensuring that the connection is closed afterward
    try:

        # opens a connection to the database
        db.openConnection()

        # executes a SQL query to fetch training data, joining measurements, tests, and samples tables
        return db.fetchInfo(
            """
            SELECT
                measurements.test_id,
                measurements.time_s,
                measurements.force_kn,
                measurements.displacement_mm,
                measurements.sample_height_mm,
                measurements.strain_ratio,
                measurements.strain_pct,
                measurements.stress_kpa,
                samples.water_content,
                samples.density_kg_m3,
                samples.initial_mass_kg
            FROM measurements
            INNER JOIN tests
                ON tests.id = measurements.test_id
            INNER JOIN samples
                ON samples.id = tests.sample_id
            ORDER BY
                measurements.test_id,
                measurements.time_s
            """
        )

    # catches any exceptions that occur during the database operations, prints an error message, 
    # and returns an empty list to indicate that no data could be fetched
    except Exception as e:

        # prints an error message indicating that there was an issue fetching the training data from the database
        print(f"Error fetching training data: {e}")
        return []

    # ensures that the database connection is closed after the operations are complete,
    # regardless of whether they were successful or if an exception was raised
    finally:

        # closes the database connection to free up resources and maintain good database hygiene
        db.closeConnection()

# sequence generator for training
def sequence_generator(df: pd.DataFrame, inputs: list, targets: list, lookback: int, horizon: int)-> object:
    """
    Generates sequences of input and target values for training a model.
    Arguments:
    - df: The DataFrame containing the data.
    - inputs: List of input feature column names.
    - targets: List of target feature column names.
    - lookback: Number of time steps to look back for input sequences.
    - horizon: Number of time steps to look ahead for target values.
    Yields tuples of (input_sequence, target_value) for each sequence in the DataFrame.
    """

    # calculates the total number of unique tests in the DataFrame and initializes a counter for total sequences generated
    total_tests = df["test_id"].nunique()
    total_sequences = 0

    # iterates over each unique test_id in the DataFrame, grouping the data by test_id
    for idx, (_, group) in enumerate(df.groupby("test_id"), start=1):

        # prints the progress of processing each test, including the current index and total number of tests, as well as the number of rows in the current group
        print(f"Processing test {idx}/{total_tests}, "f"rows={len(group)}")

        # converts the input and target columns of the current group to numpy arrays of type float32 for efficient processing
        input_values = group[inputs].to_numpy(dtype=np.float32)
        target_values = group[targets].to_numpy(dtype=np.float32)

        # iterates over the range of indices in the current group, generating sequences of input and target values based on the specified lookback and horizon
        for i in range(lookback, len(group) - horizon):

            # increments the total_sequences counter for each generated sequence
            total_sequences += 1

            # prints the total number of sequences generated every 50,000 sequences to provide feedback on the progress of sequence generation
            if total_sequences % 50000 == 0: print(f"{total_sequences:,} sequences generated")

            # yields a tuple containing the input sequence (from i-lookback to i) and the corresponding target value (at i+horizon-1)
            yield (input_values[i-lookback:i], target_values[i+horizon-1])


# builds the model based on the configuration provided
def build_model(
        config,
        n_features: int,
        lookback_steps: int,
        learning_rate: float,
        dropout: float,
        units: int):

    common_arguments = {
        "input_steps":
            lookback_steps,

        "n_features":
            n_features,

        "n_targets":
            len(config.targets),

        "units":
            units,

        "dropout":
            dropout,

        "learning_rate":
            learning_rate
    }

    if config.model == "LSTMForecaster":

        return LSTMForecaster(
            **common_arguments
        )

    if config.model == "StackedLSTMForecaster":

        return StackedLSTMForecaster(
            **common_arguments
        )

    if config.model == "BiLSTMForecaster":

        return BiLSTMForecaster(
            **common_arguments
        )

    if config.model == "CNNLSTMForecaster":

        return CNNLSTMForecaster(
            **common_arguments
        )

    if config.model == "GRUForecaster":

        return GRUForecaster(
            **common_arguments
        )

    if config.model == "DeepARForecaster":

        return DeepARForecaster(
            **common_arguments
        )

    raise ValueError(
        f"Unsupported model: {config.model}"
    )

# updates database prediction_experiment table with the new experiment
def update_prediction_experiment_table(
        model_type,
        prediction_target,

        prediction_horizon,
        lookback_steps,

        epochs,
        batch_size,
        learning_rate,
        dropout,
        units,

        training_samples,
        validation_samples,
        test_samples,

        train_split,
        validation_split,
        test_split,

        mae,
        rmse,
        r2,

        persistence_mae,
        persistence_rmse,
        persistence_r2,

        moving_average_mae,
        moving_average_rmse,
        moving_average_r2,

        linear_trend_mae,
        linear_trend_rmse,
        linear_trend_r2,

        timeseries_inputs,
        static_inputs,
        targets):

    db = Database()

    try:

        db.openConnection()

        experiment_config = json.dumps({
            "train_split":
                train_split,

            "validation_split":
                validation_split,

            "test_split":
                test_split,

            "prediction_horizon":
                prediction_horizon,

            "lookback_steps":
                lookback_steps,

            "epochs":
                epochs,

            "batch_size":
                batch_size,

            "learning_rate":
                learning_rate,

            "dropout":
                dropout,

            "units":
                units
        })

        experiment_name = (
            f"{model_type}_"
            f"lb{lookback_steps}_"
            f"h{prediction_horizon}_"
            f"{datetime.now():%Y%m%d_%H%M%S_%f}"
        )

        created_at = (
            datetime.now().isoformat()
        )

        experiment_id, _ = (
            db.insertItemsTable(
                """
                INSERT INTO prediction_experiments
                (
                    experiment_name,
                    model_type,
                    prediction_target,

                    prediction_horizon,
                    lookback_steps,

                    epochs,
                    batch_size,
                    learning_rate,
                    dropout,
                    units,

                    training_samples,
                    validation_samples,
                    test_samples,

                    mae,
                    rmse,
                    r2,

                    persistence_mae,
                    persistence_rmse,
                    persistence_r2,

                    moving_average_mae,
                    moving_average_rmse,
                    moving_average_r2,

                    linear_trend_mae,
                    linear_trend_rmse,
                    linear_trend_r2,

                    created_at,
                    experiment_config
                )
                VALUES
                (
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?
                )
                """,
                (
                    experiment_name,
                    model_type,
                    prediction_target,

                    prediction_horizon,
                    lookback_steps,

                    epochs,
                    batch_size,
                    learning_rate,
                    dropout,
                    units,

                    training_samples,
                    validation_samples,
                    test_samples,

                    mae,
                    rmse,
                    r2,

                    persistence_mae,
                    persistence_rmse,
                    persistence_r2,

                    moving_average_mae,
                    moving_average_rmse,
                    moving_average_r2,

                    linear_trend_mae,
                    linear_trend_rmse,
                    linear_trend_r2,

                    created_at,
                    experiment_config
                )
            )
        )

        if experiment_id == -1:

            raise RuntimeError(
                "Could not save the prediction experiment."
            )

        save_experiment_features(
            db=db,
            experiment_id=experiment_id,
            timeseries_inputs=timeseries_inputs,
            static_inputs=static_inputs,
            targets=targets
        )

        return experiment_id

    except Exception as error:

        print(
            "Error updating prediction experiment table: "
            f"{error}"
        )

        return -1

    finally:

        db.closeConnection()

# stores prediction samples
def store_prediction_samples(experiment_id: int, actual: list, predictions: list)->None:
    """
    Stores the prediction samples in the database for a given experiment.
    Arguments:
    - experiment_id: The ID of the experiment for which the predictions are being stored.
    - actual: The actual target values.
    - predictions: The predicted values generated by the model.
    """
    
    # creates a new instance of the Database class
    db = Database()

    try:
        # opens a connection to the database
        db.openConnection()

        # retrieves the actual target values from the evaluation data
        for actual_value, predicted_value in zip(actual[:500],predictions[:, 0][:500]):

            # inserts the actual and predicted values into the predictions table in the database
            db.insertItemsTable(
                """INSERT INTO predictions(experiment_id, measurement_id, actual_value, predicted_value, prediction_error)
                VALUES (?, ?, ?, ?, ?)""",
                (experiment_id, 0, float(actual_value), float(predicted_value), float(actual_value - predicted_value))
            )

    # handles any exceptions that occur during the database operations
    except Exception as e:

        # prints an error message if there is an exception while storing prediction samples
        print(f"Error storing prediction samples: {e}")

    finally:

        # closes the database connection
        db.closeConnection()

def build_naive_predictions(test_df, target_columns, lookback_steps, horizon):

    # creates object of the naive forecast functions
    persistence = PersistenceForecast()
    moving_average = MovingAverageForecast()
    linear_trend = LinearTrendForecast()

    
    actual = []

    pers_pred = []
    ma_pred = []
    trend_pred = []

    for _, group in test_df.groupby("test_id"):

        target_values = group[target_columns].to_numpy(dtype=np.float32)

        for i in range(lookback_steps, len(group) - horizon):

            history = target_values[i-lookback_steps:i]

            actual.append(target_values[i+horizon-1])

            pers_row = []
            ma_row = []
            trend_row = []

            for j in range(history.shape[1]):

                series = history[:, j]

                pers_row.append(persistence.predict(series, horizon))
                ma_row.append(moving_average.predict(series, horizon))
                trend_row.append(linear_trend.predict(series, horizon))

            pers_pred.append(pers_row)
            ma_pred.append(ma_row)
            trend_pred.append(trend_row)
    return (np.asarray(actual,dtype=np.float32), np.asarray(pers_pred,dtype=np.float32), np.asarray(ma_pred,dtype=np.float32),
            np.asarray(trend_pred,dtype=np.float32))

# buils a one specimen dataset for plotting purposes
def build_plot_samples(
        eval_test_ids,
        actual_values,
        predicted_values,
        targets,
        n_samples=3):

    if len(eval_test_ids) == 0:

        return {
            "samples": []
        }

    available_ids = np.unique(
        eval_test_ids
    )

    selected_ids = np.random.choice(
        available_ids,
        size=min(n_samples, len(available_ids)),
        replace=False
    )

    samples = []

    for test_id in selected_ids:

        mask = (
            eval_test_ids == test_id
        )

        plots = {}

        for idx, target in enumerate(targets):

            plots[target] = {

                "actual":
                    actual_values[
                        mask,
                        idx
                    ].tolist(),

                "predicted":
                    predicted_values[
                        mask,
                        idx
                    ].tolist()
            }

        samples.append({

            "test_id":
                int(test_id),

            "plots":
                plots
        })

    return {
        "samples": samples
    }


def build_evaluation_data(
        test_df_scaled,
        test_df_unscaled,
        inputs,
        targets,
        lookback_steps,
        horizon):

    eval_X = []
    eval_y = []
    eval_test_ids = []

    for test_id in test_df_scaled["test_id"].unique():

        group_scaled = test_df_scaled[
            test_df_scaled["test_id"] == test_id
        ]

        group_unscaled = test_df_unscaled[
            test_df_unscaled["test_id"] == test_id
        ]

        n_rows = min(
            len(group_scaled),
            len(group_unscaled)
        )

        input_values = group_scaled.iloc[:n_rows][
            inputs
        ].to_numpy(dtype=np.float32)

        target_values = group_unscaled.iloc[:n_rows][
            targets
        ].to_numpy(dtype=np.float32)

        for i in range(
            lookback_steps,
            n_rows - horizon
        ):

            eval_X.append(
                input_values[
                    i-lookback_steps:i
                ]
            )

            eval_y.append(
                target_values[
                    i+horizon-1
                ]
            )

            eval_test_ids.append(
                test_id
            )

    return (
        np.asarray(eval_X, dtype=np.float32),
        np.asarray(eval_y, dtype=np.float32),
        np.asarray(eval_test_ids)
    )

def ensure_feature(db, feature_name):

    result = db.fetchInfo(
        """
        SELECT id
        FROM features
        WHERE feature_name = ?
        """,
        (feature_name,)
    )

    if result:
        return result[0]["id"]

    feature_id, row_count = db.insertItemsTable(
        """
        INSERT INTO features (
            feature_name
        )
        VALUES (?)
        """,
        (feature_name,)
    )

    if feature_id == -1:
        raise RuntimeError(
            f'Could not create feature "{feature_name}".'
        )

    return feature_id

def save_experiment_features(
    db,
    experiment_id,
    timeseries_inputs,
    static_inputs,
    targets
):

    feature_groups = (
        (
            timeseries_inputs,
            "timeseries_input"
        ),
        (
            static_inputs,
            "static_input"
        ),
        (
            targets,
            "target"
        )
    )

    for feature_names, feature_role in feature_groups:

        for feature_name in feature_names:

            feature_id = ensure_feature(
                db,
                feature_name
            )

            result = db.insertItemsTable(
                """
                INSERT OR IGNORE INTO experiment_features (
                    experiment_id,
                    feature_id,
                    feature_role
                )
                VALUES (?, ?, ?)
                """,
                (
                    experiment_id,
                    feature_id,
                    feature_role
                )
            )

            if result == (-1, -1):
                raise RuntimeError(
                    "Could not save experiment feature "
                    f'"{feature_name}" with role '
                    f'"{feature_role}".'
                )