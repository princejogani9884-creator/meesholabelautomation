
import io
import re
from collections import OrderedDict
import streamlit as st
import fitz

st.set_page_config(page_title="Meesho Label Sorter", page_icon="📦", layout="centered")

SIZE_ORDER = {
    "XXXS": 0, "XXS": 1, "XS": 2, "S": 3, "M": 4, "L": 5,
    "XL": 6, "XXL": 7, "XXXL": 8, "4XL": 9, "5XL": 10,
    "6XL": 11, "7XL": 12, "FREE SIZE": 100, "FREESIZE": 100
}

def clean_lines(text):
    return [x.strip() for x in text.splitlines() if x.strip()]

def extract_sku_size(page):
    lines = clean_lines(page.get_text("text"))
    for i, line in enumerate(lines):
        if line.lower() == "product details":
            window = lines[i:i+35]
            for j in range(len(window) - 4):
                if (window[j].lower() == "sku" and
                    window[j+1].lower() == "size" and
                    window[j+2].lower() == "qty"):
                    data = window[j+5:j+10]
                    if len(data) >= 2:
                        return data[0], data[1]
    return None, None

def sort_pdf(pdf_bytes):
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    records = []
    sku_order = OrderedDict()
    size_first_seen = {}

    for page_no, page in enumerate(src):
        sku, size = extract_sku_size(page)
        if sku and size:
            sku = sku.strip()
            size = size.strip()
            if sku not in sku_order:
                sku_order[sku] = len(sku_order)
            key = (sku, size.upper())
            if key not in size_first_seen:
                size_first_seen[key] = len(size_first_seen)
        records.append({"page": page_no, "sku": sku, "size": size})

    def size_key(r):
        if not r["sku"]:
            return (10**9, 10**9, r["page"])
        s = re.sub(r"\s+", " ", r["size"].strip()).upper()
        return (sku_order[r["sku"]],
                0 if s in SIZE_ORDER else 1,
                SIZE_ORDER.get(s, size_first_seen[(r["sku"], s)]),
                r["page"])

    records.sort(key=size_key)

    out = fitz.open()
    for r in records:
        out.insert_pdf(src, from_page=r["page"], to_page=r["page"])

    result = out.tobytes(garbage=4, deflate=True)
    out.close()
    src.close()
    return result, records

st.title("📦 Meesho Label Sorter")
st.write("Upload your Meesho labels PDF and automatically sort it **SKU-wise → SIZE-wise**.")

st.info("Example: Cambric green_01 → S → M → L → XL → XXL → then the next SKU.")

uploaded = st.file_uploader("Upload Meesho Labels PDF", type=["pdf"])

if uploaded:
    if st.button("🚀 SORT LABELS", type="primary", use_container_width=True):
        with st.spinner("Reading and sorting labels..."):
            try:
                output, records = sort_pdf(uploaded.getvalue())
                detected = [r for r in records if r["sku"]]
                failed = [r for r in records if not r["sku"]]

                groups = OrderedDict()
                for r in records:
                    if r["sku"]:
                        groups.setdefault((r["sku"], r["size"]), 0)
                        groups[(r["sku"], r["size"])] += 1

                st.success(f"Done! {len(detected)} of {len(records)} labels detected and sorted.")

                st.subheader("📋 Sorting Summary")
                current = None
                for (sku, size), count in groups.items():
                    if sku != current:
                        current = sku
                        st.markdown(f"**{sku}**")
                    st.write(f"　{size} × {count}")

                if failed:
                    st.warning(f"{len(failed)} page(s) could not be detected and were moved to the end.")

                original_name = uploaded.name.rsplit(".", 1)[0]
                st.download_button(
                    "⬇️ Download Sorted PDF",
                    data=output,
                    file_name=f"{original_name}_sorted.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )
            except Exception as e:
                st.error(f"Could not process this PDF: {e}")

st.caption("Designed for the Meesho label format where SKU and Size appear under Product Details.")
