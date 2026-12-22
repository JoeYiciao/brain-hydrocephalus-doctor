import json
from pathlib import Path
import shutil
import sys
import tempfile

import numpy as np


def window_to_uint8(volume):
    data = np.asarray(volume, dtype=np.float32)
    finite = data[np.isfinite(data)]
    if finite.size == 0:
        return np.zeros_like(data, dtype=np.float32)

    data_min = float(np.nanmin(finite))
    data_max = float(np.nanmax(finite))
    if data_min >= 0 and data_max <= 255:
        return data.astype(np.float32)

    lower = 10.0
    upper = 90.0
    clipped = np.clip(data, lower, upper)
    return ((clipped - lower) / max(upper - lower, 1e-6) * 255.0).astype(np.float32)


def fit_slice_to_model(slice_data, target_h=512, target_w=512):
    source_h, source_w = slice_data.shape
    fitted = np.zeros((target_h, target_w), dtype=np.float32)
    copy_h = min(source_h, target_h)
    copy_w = min(source_w, target_w)
    src_y0 = 0
    src_x0 = 0
    dst_y0 = 0
    dst_x0 = 0
    fitted[dst_y0:dst_y0 + copy_h, dst_x0:dst_x0 + copy_w] = slice_data[
        src_y0:src_y0 + copy_h,
        src_x0:src_x0 + copy_w,
    ]
    return fitted, (src_y0, src_x0, dst_y0, dst_x0, copy_h, copy_w)


def restore_slice_from_model(prediction, original_shape, placement):
    src_y0, src_x0, dst_y0, dst_x0, copy_h, copy_w = placement
    restored = np.zeros(original_shape, dtype=np.uint8)
    restored[src_y0:src_y0 + copy_h, src_x0:src_x0 + copy_w] = prediction[
        dst_y0:dst_y0 + copy_h,
        dst_x0:dst_x0 + copy_w,
    ]
    return restored


def build_2d_unet_model(tf, input_shape=(512, 512, 1), channels=16, dropout_rate=0.0):
    layers = tf.keras.layers
    inputs = layers.Input(input_shape, name="input_layer")

    c1 = layers.Conv2D(channels, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(inputs)
    c1 = layers.BatchNormalization()(c1)
    c1 = layers.Conv2D(channels, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c1)
    c1 = layers.BatchNormalization()(c1)
    c1 = layers.Dropout(dropout_rate)(c1)
    p1 = layers.MaxPooling2D((2, 2))(c1)

    c2 = layers.Conv2D(channels * 2, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(p1)
    c2 = layers.BatchNormalization()(c2)
    c2 = layers.Conv2D(channels * 2, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c2)
    c2 = layers.BatchNormalization()(c2)
    c2 = layers.Dropout(dropout_rate)(c2)
    p2 = layers.MaxPooling2D((2, 2))(c2)

    c3 = layers.Conv2D(channels * 4, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(p2)
    c3 = layers.BatchNormalization()(c3)
    c3 = layers.Conv2D(channels * 4, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c3)
    c3 = layers.BatchNormalization()(c3)
    c3 = layers.Dropout(dropout_rate)(c3)
    p3 = layers.MaxPooling2D((2, 2))(c3)

    c4 = layers.Conv2D(channels * 8, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(p3)
    c4 = layers.BatchNormalization()(c4)
    c4 = layers.Conv2D(channels * 8, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c4)
    c4 = layers.BatchNormalization()(c4)
    c4 = layers.Dropout(dropout_rate)(c4)
    p4 = layers.MaxPooling2D((2, 2))(c4)

    c5 = layers.Conv2D(channels * 16, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(p4)
    c5 = layers.BatchNormalization()(c5)
    c5 = layers.Conv2D(channels * 16, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c5)
    c5 = layers.BatchNormalization()(c5)
    c5 = layers.Dropout(dropout_rate)(c5)

    u6 = layers.Conv2DTranspose(channels * 8, (2, 2), strides=(2, 2), padding="same")(c5)
    u6 = layers.concatenate([u6, c4])
    c6 = layers.Conv2D(channels * 8, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(u6)
    c6 = layers.BatchNormalization()(c6)
    c6 = layers.Conv2D(channels * 8, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c6)
    c6 = layers.BatchNormalization()(c6)
    c6 = layers.Dropout(dropout_rate)(c6)

    u7 = layers.Conv2DTranspose(channels * 4, (2, 2), strides=(2, 2), padding="same")(c6)
    u7 = layers.concatenate([u7, c3])
    c7 = layers.Conv2D(channels * 4, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(u7)
    c7 = layers.BatchNormalization()(c7)
    c7 = layers.Conv2D(channels * 4, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c7)
    c7 = layers.BatchNormalization()(c7)
    c7 = layers.Dropout(dropout_rate)(c7)

    u8 = layers.Conv2DTranspose(channels * 2, (2, 2), strides=(2, 2), padding="same")(c7)
    u8 = layers.concatenate([u8, c2])
    c8 = layers.Conv2D(channels * 2, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(u8)
    c8 = layers.BatchNormalization()(c8)
    c8 = layers.Conv2D(channels * 2, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c8)
    c8 = layers.BatchNormalization()(c8)
    c8 = layers.Dropout(dropout_rate)(c8)

    u9 = layers.Conv2DTranspose(channels, (2, 2), strides=(2, 2), padding="same")(c8)
    u9 = layers.concatenate([u9, c1], axis=3)
    c9 = layers.Conv2D(channels, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(u9)
    c9 = layers.BatchNormalization()(c9)
    c9 = layers.Conv2D(channels, (3, 3), activation="relu", kernel_initializer="he_normal", padding="same")(c9)
    c9 = layers.BatchNormalization()(c9)
    c9 = layers.Dropout(dropout_rate)(c9)

    outputs = layers.Conv2D(1, (1, 1), activation="sigmoid")(c9)
    return tf.keras.Model(inputs=[inputs], outputs=[outputs])


def load_legacy_hdf5_weights(model, model_path):
    import h5py

    loaded_layers = 0
    with h5py.File(model_path, "r") as handle:
        if "model_weights" not in handle:
            raise ValueError("missing model_weights group")

        model_weights = handle["model_weights"]
        for layer in model.layers:
            if layer.name not in model_weights or not layer.weights:
                continue

            layer_group = model_weights[layer.name]
            if layer.name in layer_group:
                layer_group = layer_group[layer.name]

            values = []
            for variable in layer.weights:
                variable_name = variable.name.split("/")[-1]
                candidates = [variable_name]
                if not variable_name.endswith(":0"):
                    candidates.append(f"{variable_name}:0")

                dataset = None
                for candidate in candidates:
                    if candidate in layer_group:
                        dataset = layer_group[candidate]
                        break
                if dataset is None:
                    values = []
                    break
                values.append(np.asarray(dataset))

            if values:
                layer.set_weights(values)
                loaded_layers += 1

    if loaded_layers == 0:
        raise ValueError("no compatible layer weights were loaded")
    return loaded_layers


def load_segmentation_model(tf, model_path):
    try:
        return tf.keras.models.load_model(str(model_path), compile=False)
    except Exception as load_model_error:
        tf.keras.backend.clear_session()
        model = build_2d_unet_model(tf)
        try:
            model.load_weights(str(model_path))
            return model
        except Exception:
            temp_path = Path(tempfile.gettempdir()) / f"{Path(model_path).stem}.weights.h5"
            shutil.copyfile(model_path, temp_path)
            try:
                model.load_weights(str(temp_path))
                return model
            except Exception as load_weights_error:
                try:
                    load_legacy_hdf5_weights(model, model_path)
                    return model
                except Exception as legacy_error:
                    pass
                raise RuntimeError(
                    f"Unable to load anatomy weights {model_path}: "
                    f"load_model failed with {load_model_error}; "
                    f"load_weights failed with {load_weights_error}; "
                    f"legacy_hdf5 failed with {legacy_error}"
                ) from legacy_error


def predict_mask(tf, original_array, model_path, threshold=0.5, batch_size=8):
    model = load_segmentation_model(tf, model_path)
    volume = np.asarray(original_array, dtype=np.float32)
    size_x, size_y, depth = volume.shape
    output = np.zeros((size_x, size_y, depth), dtype=np.uint8)

    batch = []
    placements = []
    indices = []
    for z_index in range(depth):
        fitted, placement = fit_slice_to_model(volume[:, :, z_index])
        batch.append(fitted[..., np.newaxis])
        placements.append(placement)
        indices.append(z_index)

        if len(batch) < batch_size and z_index < depth - 1:
            continue

        predictions = model.predict(np.asarray(batch, dtype=np.float32), verbose=0)
        if isinstance(predictions, (list, tuple)):
            predictions = predictions[0]
        predictions = np.asarray(predictions)
        if predictions.ndim == 4 and predictions.shape[-1] == 1:
            predictions = predictions[..., 0]
        predictions = np.squeeze(predictions)
        if predictions.ndim == 2:
            predictions = predictions[np.newaxis, ...]

        for batch_index, prediction in enumerate(predictions):
            binary = (prediction >= threshold).astype(np.uint8)
            output[:, :, indices[batch_index]] = restore_slice_from_model(
                binary,
                (size_x, size_y),
                placements[batch_index],
            )

        batch = []
        placements = []
        indices = []

    return output


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: anatomy_worker.py manifest.json")

    import tensorflow as tf

    manifest_path = Path(sys.argv[1])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    with np.load(manifest["input_npz"]) as data:
        original_array = data["volume"].astype(np.float32)

    batch_size = int(manifest.get("batch_size", 8))
    default_threshold = float(manifest.get("threshold", 0.5))
    outputs = {}
    for item in manifest.get("models", []):
        key = item["key"]
        model_path = Path(item["path"])
        threshold = float(item.get("threshold", default_threshold))
        outputs[key] = predict_mask(tf, original_array, model_path, threshold, batch_size)

    np.savez_compressed(manifest["output_npz"], **outputs)
    print(json.dumps({"status": "success", "masks": list(outputs.keys())}))


if __name__ == "__main__":
    main()
