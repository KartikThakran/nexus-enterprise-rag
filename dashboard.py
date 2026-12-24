"""Streamlit client. Credentials stay in the current session."""
import httpx
import streamlit as st

st.set_page_config(page_title="NEXUS · Knowledge workspace", page_icon="✳", layout="wide")
st.markdown("""<style>
.block-container {max-width:1120px;padding-top:3.5rem}
h1,h2,h3 {letter-spacing:-.035em}
[data-testid="stSidebar"] {border-right:1px solid #dfeae7}
.brand {font-weight:800;font-size:1.6rem;letter-spacing:.11em;color:#006858}
.eyebrow {font-size:.72rem;font-weight:700;letter-spacing:.15em;color:#006858}
</style>""", unsafe_allow_html=True)
st.sidebar.markdown('<div class="brand">✳ NEXUS</div>', unsafe_allow_html=True)
st.sidebar.caption("Document intelligence")
st.sidebar.divider()


def request(method, path, **kwargs):
    try:
        response = httpx.request(method, "http://api:8000" + path, timeout=180,
                                 headers={"X-API-Key": st.session_state.access}, **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code < 500:
            st.error(str(exc.response.json().get("detail", "Request rejected")))
        else:
            st.error("Service error. Check API logs.")
    except (httpx.HTTPError, UnicodeError):
        st.error("Unable to reach NEXUS. Check the API and access key.")
    st.stop()


if "access" not in st.session_state:
    st.title("Knowledge workspace")
    with st.form("signin"):
        key = st.text_input("Access key", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            st.session_state.access = key
            st.rerun()
    st.stop()

if st.sidebar.button("Sign out"):
    st.session_state.clear()
    st.rerun()

library = request("GET", "/documents")
docs = library["documents"]
admin = library["role"] == "admin"
st.sidebar.caption(f"{library['role'].upper()}  /  WORKSPACE")
view = st.sidebar.radio("Navigation", ["Ask & search", "Library"], label_visibility="collapsed")
st.sidebar.divider()
st.sidebar.metric("Documents", len(docs))
st.sidebar.metric("Indexed passages", sum(d["chunks"] for d in docs))
st.sidebar.caption("MiniLM · 384 dimensions")
if message := st.session_state.pop("notice", ""):
    st.success(message)

if view == "Library":
    st.title("Document library")
    if admin:
        with st.form("upload", clear_on_submit=True):
            collection = st.text_input("Collection", "General", max_chars=60)
            file = st.file_uploader("Add a document", type=["pdf", "docx", "txt", "md", "markdown"])
            if st.form_submit_button("Index document", type="primary") and file:
                with st.spinner("Extracting and embedding text…"):
                    doc = request("POST", "/documents", files={"file": (file.name, file.getvalue())},
                                  data={"collection": collection})
                st.session_state.notice = f"Indexed {doc['chunks']} passages."
                st.rerun()
    for doc in docs:
        with st.expander(f"{doc['name']} · {doc['collection']}"):
            st.text(f"{doc['chunks']} passages  /  Added {doc['created_at'][:10]}")
            if admin and st.checkbox("Confirm permanent removal", key=f"confirm{doc['id']}"):
                if st.button("Delete document", key=f"delete{doc['id']}"):
                    request("DELETE", f"/documents/{doc['id']}")
                    st.session_state.notice = "Document and embeddings deleted."
                    st.rerun()
    st.stop()

st.markdown('<div class="eyebrow">KNOWLEDGE EXPLORER</div>', unsafe_allow_html=True)
st.title("Ask your documents")
st.caption("Find a cited answer or explore matching passages across your library.")
if not docs:
    st.info("Your library is empty. An administrator can add documents in Library.")
    st.stop()
left, middle, right = st.columns([2, 3, 1])
collection = left.selectbox("Collection", [None] + sorted({d["collection"] for d in docs}),
                            format_func=lambda x: x or "All collections")
names = {d["id"]: d["name"] + " · " + d["collection"] for d in docs
         if not collection or d["collection"] == collection}
doc_id = middle.selectbox("Document", [None, *names], format_func=lambda x: names.get(x, "All documents"))
limit = right.selectbox("Results", [3, 5, 10])
with st.form("question"):
    question = st.text_input("Question or search terms", placeholder="How long are audit logs retained?",
                             max_chars=500)
    a, b, _ = st.columns([1, 1, 3])
    ask = a.form_submit_button("Ask NEXUS", type="primary", use_container_width=True)
    search = b.form_submit_button("Search", use_container_width=True)
if (ask or search) and question.strip():
    with st.spinner("Reviewing evidence…"):
        result = request("POST", "/ask" if ask else "/search",
                         json=dict(question=question, collection=collection, document_id=doc_id, limit=limit))
    if ask:
        with st.container(border=True):
            st.markdown('<div class="eyebrow">ANSWER</div>', unsafe_allow_html=True)
            st.text(result["answer"])
            st.caption(f"Extractive · {result['mode']}")
    st.subheader("Retrieved passages")
    st.caption("Cosine similarity measures relevance, not the probability of a correct answer.")
    for hit in result["passages"]:
        with st.container(border=True):
            page = f" · p. {hit['page']}" if hit["page"] else ""
            st.caption(f"{hit['collection']}  /  {hit['name']}{page} · Chunk {hit['chunk']}  /  {hit['relevance']:.3f}")
            st.text(hit["content"])
