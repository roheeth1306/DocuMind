import os
import shutil
import tempfile

import streamlit as st

from document_processor import extract_pages, chunk_pages
from vector_store import build_index, search, save_store, load_store
from llm import ask_llm

st.set_page_config(page_title="DocuMind", page_icon="📄", layout="wide")


def show_sources(sources):
    with st.expander("Sources"):
        for i, chunk in enumerate(sources, start=1):
            st.markdown(
                f"**Source {i}: {chunk['source']}, page {chunk['page']}** "
                f"(score {chunk['score']:.2f})"
            )
            st.write(chunk["text"])


# Load saved documents on first run
if "index" not in st.session_state:
    saved_index, saved_chunks = load_store()
    if saved_index is not None:
        st.session_state.index = saved_index
        st.session_state.chunks = saved_chunks

if "messages" not in st.session_state:
    st.session_state.messages = []

# ---------- Sidebar ----------
with st.sidebar:
    st.title("📄 DocuMind")
    st.caption("Ask questions about your documents. Everything runs locally.")

    uploaded_files = st.file_uploader(
        "Upload PDF documents", type="pdf", accept_multiple_files=True
    )

    if st.button("Process documents", type="primary", use_container_width=True):
        if not uploaded_files:
            st.warning("Please choose at least one PDF first.")
        else:
            all_chunks = []
            with st.spinner("Reading and indexing your documents..."):
                for file in uploaded_files:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                        tmp.write(file.read())
                        path = tmp.name
                    pages = extract_pages(path)
                    all_chunks += chunk_pages(pages, file.name)
                    os.remove(path)

                if all_chunks:
                    index = build_index(all_chunks)
                    st.session_state.chunks = all_chunks
                    st.session_state.index = index
                    st.session_state.messages = []
                    save_store(index, all_chunks)
                    st.success(f"Ready! Indexed {len(all_chunks)} chunks.")
                else:
                    st.error("No readable text found. Try a higher-resolution scan or check the OCR language.")

    if "chunks" in st.session_state:
        st.divider()
        st.subheader("Loaded documents")
        names = sorted({c["source"] for c in st.session_state.chunks})
        for name in names:
            st.write(f"• {name}")
        st.caption(f"{len(st.session_state.chunks)} chunks indexed")

        if st.button("Clear all documents", use_container_width=True):
            shutil.rmtree("data", ignore_errors=True)
            for key in ["index", "chunks", "messages"]:
                st.session_state.pop(key, None)
            st.rerun()

# ---------- Main area ----------
st.header("Ask your documents")

if "index" not in st.session_state:
    st.info("Upload a PDF in the sidebar and click **Process documents** to start.")
else:
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                show_sources(msg["sources"])

    question = st.chat_input("Ask a question about your documents")

    if question:
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                top_chunks = search(
                    st.session_state.index, st.session_state.chunks, question
                )
                answer = ask_llm(question, top_chunks)
            st.markdown(answer)
            show_sources(top_chunks)

        st.session_state.messages.append({"role": "user", "content": question})
        st.session_state.messages.append(
            {"role": "assistant", "content": answer, "sources": top_chunks}
        )