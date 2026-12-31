# How SpendWise AI learns to suggest categories

A beginner's guide, using this project's own code.

## 1. Supervised machine learning

Normal programming: you write the rules ("if the text says uber, it is Transport").
Machine learning: you give **examples with answers**, and the computer works out the
rules. "Supervised" means every example comes with the correct answer.

## 2. Dataset

The collection of examples: `ml/data/expense_descriptions.csv`.

| description | category | group |
| --- | --- | --- |
| dominos pizza order | Food | 1 |
| domino's pizza | Food | 1 |
| uber ride | Transport | ... |

These 716 usable examples were written for this project. They are illustrations,
not anyone's real spending.

## 3. Features and labels

- **Feature**: what the model looks at (the description).
- **Label**: what it must answer (the category).

## 4. Data preprocessing

Cleaning, done in `ml/data_preparation.py` with Pandas:

- drop rows with missing values;
- refuse unknown categories (a typo like "Fodo" would become an 11th category);
- normalise text: `Domino's PIZZA, order #4521` becomes `dominos pizza order`;
- remove duplicates.

NumPy is used in `ml/train.py` to work with the tables of probabilities.

## 5. NLP

*Natural language processing* means getting computers to work with human language.
Ours is a very small case: reading a few words.

## 6. TF-IDF

A model can only do arithmetic, so text must become numbers.

**Tokenisation** splits text into pieces (tokens). We use two kinds:

- words and word pairs: `electricity`, `bill`, `electricity bill`;
- letter pieces of 3 to 5 characters: `dom`, `omin`, `mino`... so the misspelling
  `dominoz` still shares most pieces with `dominos`.

**TF-IDF** gives each token a score in each description:

- **TF** (term frequency): how often the token appears in this description;
- **IDF** (inverse document frequency): rarer across all descriptions means bigger.

So in "pizza order", `pizza` scores higher than `order`, because "order" appears in
many categories and says less. Each description becomes a long row of numbers,
mostly zeros. That row is the input to the classifier.

## 7. Logistic Regression

Despite the name, it classifies. For each category it learns a **weight** for every
token: `pizza` gets a large weight for Food, `uber` for Transport. For a new
description it adds up the weights of the tokens present, one total per category,
and turns the ten totals into ten probabilities that add to 100%.

`C` controls how large the weights may grow. `class_weight="balanced"` stops
categories with more examples from dominating.

## 8. Training and testing

Testing on the training examples is like an exam with the questions seen in advance.
So `ml/train.py`:

1. locks away one fifth (144 examples) for the final test;
2. **stratifies**: keeps a similar mix of categories in both parts;
3. keeps each **group** on one side, so "dominos pizza" cannot be studied and then
   tested as "domino's pizza order" (this cheating is called **data leakage**);
4. compares settings by **cross-validation**: the training part is cut in five, and
   each piece takes a turn as a mini test;
5. tests once on the locked-away examples;
6. then trains the saved model on everything.

A fixed `random_state=42` makes the split repeatable.

## 9. Accuracy, precision, recall, F1

- **Accuracy**: share of all test examples answered correctly (70.8%).
- **Precision** for Food: when it says Food, how often is it right? (0.73)
- **Recall** for Food: of the real Food examples, how many did it find? (0.69)
- **F1**: one number combining precision and recall; high only if both are.
- **Confusion matrix**: a table of true category against predicted category. It
  shows *which* mix-ups happen, such as Groceries predicted as Other.

**Confidence threshold.** The model always has a favourite, even for nonsense. We
show it only from 60% up. On the test set that covered 61% of examples, and 86% of
those were right.

## 10. Saving and loading

Training produces numbers (vocabulary and weights). `joblib.dump` writes them to
`ml/models/category_model.joblib`; `joblib.load` reads them back without training
again. The vectoriser and classifier are saved together as a scikit-learn
**Pipeline**, so prediction treats text exactly as training did.

Only load model files you made yourself: opening a stranger's file can run code.

## 11. How Flask uses the model

1. You type a description. After a 0.6 second pause, `suggest.js` sends it to
   `POST /api/ml/predict-category`.
2. `app/routes/suggestions.py` checks the input.
3. `ml/predict.py` loads the model (once) and calculates probabilities.
4. The reply fills the category, or says it is not sure.
5. You decide what is saved.

Flask never trains the model. Training is a separate command you run.

## Try it yourself

Add a few rows to the CSV (give each new phrase a new group number), run
`python -m ml.train`, and compare the scores.
