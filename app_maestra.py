import os
import re
import csv
import time
import json
import shutil
import urllib.request
import xml.etree.ElementTree as ET
from Bio import Entrez
import streamlit as st

# --- Configuración Visual ---
st.set_page_config(page_title="Mining Ortho-Evidence", page_icon="🦴", layout="wide")

st.title("🦴 Mining Ortho-Evidence v2.0 (Cloud Edition)")
st.markdown("Generador de Corpus para NotebookLM. **Descarga tus resultados en .zip**")

# --- Funciones Técnicas ---
def limpiar_texto_xml(elemento):
    if elemento is None: return ""
    texto = "".join(elemento.itertext())
    return " ".join(texto.split())

def xml_a_markdown(xml_string, titulo, pmid, año):
    try:
        root = ET.fromstring(xml_string)
        md_lines = [f"# {titulo}", f"**PMID:** {pmid} | **Año:** {año}", "\n---\n"]
        body = root.find('.//body')
        if body is None: return None
        for sec in body.findall('.//sec'):
            sec_title = sec.find('title')
            if sec_title is not None:
                md_lines.append(f"\n## {limpiar_texto_xml(sec_title)}\n")
            for p in sec.findall('p'):
                texto_parrafo = limpiar_texto_xml(p)
                if texto_parrafo: md_lines.append(f"{texto_parrafo}\n")
        return "\n".join(md_lines)
    except: return None

# --- Interfaz Lateral ---
with st.sidebar:
    st.header("Configuración")
    user_email = st.text_input("Correo (NCBI):", "tu_correo@email.com")
    api_key = st.text_input("API Key (Opcional):", type="password")
    st.divider()
    st.info("Diseñado para dispositivos móviles y escritorio. El resultado se entregará en un archivo comprimido .zip")

# --- Panel Principal ---
col1, col2 = st.columns([2, 1])

with col1:
    termino = st.text_input("Término de búsqueda (PubMed Syntax):", value='"shoulder impingement" OR "rotator cuff"')
    folder_name = st.text_input("Nombre de la carpeta/zip de salida:", value="Mi_Investigacion")

with col2:
    años = st.slider("Rango de años:", 2010, 2026, (2021, 2026))
    max_res = st.number_input("Máximo de resultados iniciales:", 10, 9999, 500)

if st.button("🚀 Iniciar Pipeline de Extracción"):
    if "tu_correo" in user_email:
        st.error("Por favor, introduce un correo real en la barra lateral.")
    else:
        Entrez.email = user_email
        if api_key: Entrez.api_key = api_key
        
        # Crear directorios temporales en el servidor
        ruta_base = os.path.join(os.getcwd(), folder_name)
        carpeta_txt = os.path.join(ruta_base, "Textos_Completos")
        os.makedirs(carpeta_txt, exist_ok=True)
        
        archivo_md_general = os.path.join(ruta_base, 'Corpus_Abstracts.md')
        archivo_csv = os.path.join(ruta_base, 'Catalogo_Triaje.csv')
        
        status = st.status("Ejecutando Pipeline...", expanded=True)
        status.write("🔍 Buscando identificadores en PubMed...")
        
        handle = Entrez.esearch(db="pubmed", term=termino, retmax=max_res, 
                                mindate=str(años[0]), maxdate=str(años[1]), datetype="pdat")
        pmids = Entrez.read(handle).get("IdList", [])
        status.write(f"✅ Identificados {len(pmids)} artículos.")

        if pmids:
            articulos_alta = []
            keywords = ['meta-analysis', 'systematic review', 'randomized controlled trial', 'comparative study']
            prog = st.progress(0)
            
            status.write("🔬 Filtrando Evidencia Nivel 1 y 2...")
            for i, pmid in enumerate(pmids):
                try:
                    fetch = Entrez.efetch(db="pubmed", id=pmid, retmode="xml")
                    paper = Entrez.read(fetch)['PubmedArticle'][0]
                    fetch.close()
                    
                    types = ", ".join([str(t) for t in paper['MedlineCitation']['Article'].get('PublicationTypeList', [])])
                    
                    if any(k in types.lower() for k in keywords):
                        article_data = {
                            'PMID': pmid,
                            'Titulo': paper['MedlineCitation']['Article'].get('ArticleTitle', 'S/T'),
                            'Tipo': types,
                            'Abstract': " ".join([str(t) for t in paper['MedlineCitation']['Article'].get('Abstract', {}).get('AbstractText', ["S/A"])]),
                            'DOI': "N/D"
                        }
                        for el in paper['MedlineCitation']['Article'].get('ELocationID', []):
                            if el.attributes.get('EIdType') == 'doi': article_data['DOI'] = str(el)
                        
                        articulos_alta.append(article_data)
                except: pass
                prog.progress((i + 1) / len(pmids))
            
            status.write(f"📊 {len(articulos_alta)} artículos de alta evidencia. Generando archivos...")
            
            with open(archivo_md_general, 'w', encoding='utf-8') as f_md, open(archivo_csv, 'w', newline='', encoding='utf-8') as f_csv:
                f_md.write(f"# Corpus Alta Evidencia: {termino}\n---\n\n")
                writer = csv.DictWriter(f_csv, fieldnames=['PMID', 'Año', 'Titulo', 'Tipo de Estudio', 'Acceso', 'DOI'])
                writer.writeheader()
                
                for art in articulos_alta:
                    try:
                        summ = Entrez.read(Entrez.esummary(db="pubmed", id=art['PMID']))
                        año_pub = re.search(r'\d{4}', summ[0]['PubDate']).group(0) if re.search(r'\d{4}', summ[0]['PubDate']) else "N/D"
                        
                        url_conv = f"https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/?ids={art['PMID']}&format=json"
                        with urllib.request.urlopen(url_conv) as resp:
                            data_json = json.loads(resp.read().decode())
                        
                        pmcid = data_json['records'][0].get('pmcid')
                        acceso = "GRATIS" if pmcid else "PAGO"
                        
                        f_md.write(f"## {art['Titulo']}\n**PMID:** {art['PMID']} | **DOI:** {art['DOI']} | **Año:** {año_pub}\n**Tipo:** {art['Tipo']}\n**Abstract:**\n{art['Abstract']}\n\n---\n\n")
                        writer.writerow({'PMID': art['PMID'], 'Año': año_pub, 'Titulo': art['Titulo'], 'Tipo de Estudio': art['Tipo'], 'Acceso': acceso, 'DOI': art['DOI']})
                        
                        if pmcid:
                            xml_f = Entrez.efetch(db="pmc", id=pmcid, retmode="xml").read()
                            md = xml_a_markdown(xml_f, art['Titulo'], art['PMID'], año_pub)
                            if md:
                                filename = f"PMID_{art['PMID']}.md"
                                with open(os.path.join(carpeta_txt, filename), 'w', encoding='utf-8') as f_md_full:
                                    f_md_full.write(md)
                    except: pass
            
            status.write("📦 Comprimiendo resultados...")
            # Empaquetar la carpeta en un ZIP
            shutil.make_archive(ruta_base, 'zip', ruta_base)
            
            status.update(label="✅ Pipeline Completado", state="complete")
            st.balloons()
            
            # Mostrar el botón gigante de descarga
            with open(f"{ruta_base}.zip", "rb") as f_zip:
                st.download_button(
                    label="📥 DESCARGAR RESULTADOS (.zip)",
                    data=f_zip,
                    file_name=f"{folder_name}.zip",
                    mime="application/zip",
                    type="primary" # Botón resaltado en la UI
                )