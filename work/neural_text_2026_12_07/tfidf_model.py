"""History + compact TF-IDF text MLP. Everything (imputer, vocabulary, idf, SVD, scaler, MLP) is fitted
only on the rows passed to fit(); no labels are used for the text representation."""
import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.neural_network import MLPClassifier
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
TOKEN_PATTERN = r"(?u)\b[a-z_][a-z_]{2,}\b"
K = 4; MIN_TASKS = 3; MIN_FAMILIES = 2


class FieldSVD:
    def fit(self, docs, tasks, families):
        self.vocab = []; self.k = 0
        try:
            cv = CountVectorizer(token_pattern=TOKEN_PATTERN, lowercase=False, binary=True); M = cv.fit_transform(docs).tocsc()
        except ValueError:                      # no tokens at all
            return self
        tasks = np.asarray(tasks); families = np.asarray(families); names = cv.get_feature_names_out()
        for j, tok in enumerate(names):
            rows = M.indices[M.indptr[j]:M.indptr[j + 1]]
            if len(set(tasks[rows])) >= MIN_TASKS and len(set(families[rows])) >= MIN_FAMILIES:
                self.vocab.append(str(tok))
        if len(self.vocab) < 2:
            return self
        self.tfidf = TfidfVectorizer(token_pattern=TOKEN_PATTERN, lowercase=False, vocabulary=self.vocab,
                                     sublinear_tf=True, norm='l2', smooth_idf=True).fit(docs)
        self.k = min(K, len(self.vocab) - 1)
        self.svd = TruncatedSVD(n_components=self.k, algorithm='randomized', n_iter=7, random_state=0).fit(self.tfidf.transform(docs))
        return self

    def transform(self, docs):
        out = np.zeros((len(docs), K))
        if self.k:
            out[:, :self.k] = self.svd.transform(self.tfidf.transform(docs))
        return out

    def coverage(self, docs):
        if not self.k: return 0.0
        return float(np.mean(self.tfidf.transform(docs).getnnz(axis=1) > 0))


class TfidfMLP:
    def __init__(self, settings, seed):
        self.settings = dict(settings); self.seed = seed

    def _z(self, Xh, comp, rep):
        return np.hstack([self.imputer.transform(Xh), self.compiler.transform(comp), self.repair.transform(rep)])

    def fit(self, Xh, comp, rep, y, w, tasks, families):
        S = self.settings
        self.imputer = SimpleImputer(strategy='constant', fill_value=0, add_indicator=True, keep_empty_features=True).fit(Xh)
        self.compiler = FieldSVD().fit(comp, tasks, families)
        self.repair = FieldSVD().fit(rep, tasks, families)
        Z = self._z(Xh, comp, rep)
        self.scaler = StandardScaler().fit(Z)
        self.mlp = MLPClassifier(hidden_layer_sizes=tuple(S['hidden_layer_sizes']), activation=S['activation'], solver=S['solver'],
                                 alpha=S['alpha'], max_iter=S['max_iter'], max_fun=S['max_fun'], tol=S['tol'], random_state=self.seed)
        self.mlp.fit(self.scaler.transform(Z), y, sample_weight=w)
        self.classes_ = self.mlp.classes_
        self.scaler_rows_ = Z.shape[0]
        return self

    def predict_proba(self, Xh, comp, rep):
        return self.mlp.predict_proba(self.scaler.transform(self._z(Xh, comp, rep)))
