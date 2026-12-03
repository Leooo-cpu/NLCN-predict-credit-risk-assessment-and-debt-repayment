from sklearn.pipeline import Pipeline


class FoldWeightedPipeline(Pipeline):
    """Compute XGBoost's class weight from each calibration fit partition."""

    def fit(self, X, y=None, **params):
        self.set_params(model__scale_pos_weight=float((y == 0).sum() / (y == 1).sum()))
        return super().fit(X, y, **params)


def base_pipeline(estimator):
    """Retrieve the predecessor of the sigmoid, or a legacy uncalibrated bundle."""
    folds = getattr(estimator, "calibrated_classifiers_", None)
    return folds[0].estimator if folds else estimator
