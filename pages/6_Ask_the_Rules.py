import streamlit as st

from rag import retriever
from common import llm

st.set_page_config(page_title="Ask the Rules", page_icon="\U0001F4DA", layout="centered")
st.title("Ask the Rules")
st.caption(
    "Ask a plain-language question about PPF, EPF, NPS or APY rules. Answers are "
    "generated locally (Ollama) and grounded only in the scheme-rule documents in "
    "this project's knowledge/ folder — with the source passages shown. "
    "Informational only, not financial advice."
)

# Surface setup state up front rather than failing on submit.
if not retriever.index_exists():
    st.warning(
        "The rules index hasn't been built yet. From the project root run:\n\n"
        "```\npip install -r requirements-ai.txt\npython rag/ingest.py\n```\n\n"
        "That builds a local search index from the knowledge/ folder (rebuildable "
        "any time; nothing is sent to the cloud)."
    )

question = st.text_input(
    "Your question",
    placeholder="e.g. What is the PPF annual deposit cap? Can I switch my NPS fund manager?",
)

if st.button("Ask", type="primary") and question.strip():
    try:
        with st.spinner("Searching the rules and answering locally…"):
            response, sources = retriever.answer(question.strip())
        st.markdown(response)
        if sources:
            with st.expander(f"Sources ({len(sources)} passage(s) used)"):
                for c in sources:
                    st.markdown(
                        f"**{c.scheme} — {c.heading}** "
                        f"_(similarity {c.similarity:.2f}, {c.source})_\n\n{c.text}"
                    )
    except retriever.IndexMissingError as e:
        st.error(str(e))
    except RuntimeError as e:
        # Raised by llm.generate() when Ollama isn't reachable.
        st.error(str(e))

st.divider()
_ollama = "running" if llm.is_available() else "not detected"
st.caption(f"Local Ollama server: **{_ollama}**. Answers require it to be running.")
