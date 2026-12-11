"""Automatic test for DocuMind: measures retrieval, answer accuracy and refusals.

Run:  python eval.py
Needs Ollama running with your model installed.
"""

import sys

from document_processor import chunk_pages, extract_pages
from llm import LLMError, ask_llm
from vector_store import build_index, search

PDF = "sample_docs/Nova_Retail_Annual_Report_FY2025.pdf"

# (question, words the answer must contain, correct page or None if it should be refused)
TESTS = [
    ("Who is the CEO of Nova Retail?", ["Meera Iyer"], 3),
    ("How many stores does the company have, and how many opened this year?", ["140", "25"], 2),
    ("Which segment earns the most revenue, and what share?", ["Apparel", "55"], 3),
    ("What are the company's plans for FY2026?", ["30", "15"], 6),
    ("What was the net profit in FY2024?", ["27"], 4),
    ("What was the earnings per share in FY2025?", ["7.60"], 4),
    ("What were the total assets as at 31 March 2025?", ["410"], 5),
    ("Who is the CFO of the company?", None, None),
    ("What was the share price on 31 March 2025?", None, None),
    ("How many stores does Nova Retail have in Germany?", None, None),
    ("Which business line brings in the largest portion of sales?", ["Apparel", "55"], 3),
    ("How did profit change compared with last year?", ["41"], 4),
    ("Is the company more or less indebted than last year?", ["0.45", "0.62"], 5),
    ("How big is the workforce?", ["4200"], 3),
    ("Who audits the company's accounts?", ["Sundar"], 6),
    ("What fraction of sales came from the internet in FY2025 and before that?", ["22", "15"], 3),
    ("By how much did revenue grow in INR crore from FY2024 to FY2025?", ["82"], 4),
    ("What was the dividend per share in FY2024?", None, None),
    ("What is the company's revenue in US dollars?", None, None),
]


def main():
    pages = extract_pages(PDF)
    chunks = chunk_pages(pages, PDF)
    index = build_index(chunks)
    print(f"Indexed {len(chunks)} chunks from {PDF}\n")

    retrieval_ok = answer_ok = refuse_ok = 0
    answerable = sum(1 for test in TESTS if test[1])
    unanswerable = len(TESTS) - answerable

    for number, (question, keywords, page) in enumerate(TESTS, start=1):
        top = search(index, chunks, question)
        try:
            answer = ask_llm(question, top)
        except LLMError as error:
            sys.exit(f"\nStopped: {error}")

        if keywords:  # a question that HAS an answer in the document
            found_page = page in [chunk["page"] for chunk in top]
            clean = answer.replace(",", "").lower()
            correct = all(word.lower() in clean for word in keywords)
            retrieval_ok += found_page
            answer_ok += correct
            print(f"Q{number}: retrieval {'OK' if found_page else 'FAIL'} | answer {'OK' if correct else 'FAIL'}")
            if not correct:
                print("   Question:", question)
                print("   Model said:", answer)
        else:  # a question that should be refused
            refused = "could not find" in answer.lower()
            refuse_ok += refused
            print(f"Q{number}: refusal {'OK' if refused else 'FAIL'}")
            if not refused:
                print("   Question:", question)
                print("   Model said:", answer)

    print("\n--- RESULTS ---")
    print(f"Right page retrieved: {retrieval_ok}/{answerable}")
    print(f"Correct answers:      {answer_ok}/{answerable}")
    print(f"Correct refusals:     {refuse_ok}/{unanswerable}")


if __name__ == "__main__":
    main()
