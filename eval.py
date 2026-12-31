from document_processor import extract_pages, chunk_pages
from vector_store import build_index, search
from llm import ask_llm

PDF = "sample.pdf"

# (question, words the answer must contain, correct page or None)
TESTS = [
    ("How much are ABC Company's total assets at 31 December 2017?", ["57000"], 4),
    ("What happens to equity when goods that cost 1,500 EUR are sold for 1,900 EUR?", ["400"], 5),
    ("Whose liabilities are banknotes?", ["central bank"], 18),
    ("Does the Basel Committee have legal authority over banks?", ["not"], 44),
    ("What five parameters determine a bond's future cash flows?", ["face value", "coupon rate", "maturity"], 49),
    ("What is the current repo rate of the Reserve Bank of India?", None, None),
]

pages = extract_pages(PDF)
chunks = chunk_pages(pages, PDF)
index = build_index(chunks)

retrieval_ok = answer_ok = refuse_ok = 0
answerable = sum(1 for t in TESTS if t[1])
unanswerable = len(TESTS) - answerable

for number, (question, keywords, page) in enumerate(TESTS, start=1):
    top = search(index, chunks, question)
    answer = ask_llm(question, top)

    if keywords:  # question that HAS an answer in the document
        found_page = page in [c["page"] for c in top]
        clean = answer.replace(",", "").lower()
        correct = all(k.lower() in clean for k in keywords)
        retrieval_ok += found_page
        answer_ok += correct
        if not correct:
            print("   Question:", question)
            print("   Model said:", answer)
        print(f"Q{number}: retrieval {'OK' if found_page else 'FAIL'} | "
              f"answer {'OK' if correct else 'FAIL'}")
    else:  # question that should be refused
        refused = "could not find" in answer.lower()
        refuse_ok += refused
        print(f"Q{number}: refusal {'OK' if refused else 'FAIL'}")

print("\n--- RESULTS ---")
print(f"Right page retrieved: {retrieval_ok}/{answerable}")
print(f"Correct answers:      {answer_ok}/{answerable}")
print(f"Correct refusals:     {refuse_ok}/{unanswerable}")