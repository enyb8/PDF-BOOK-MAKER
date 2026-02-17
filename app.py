"""
PDF Book Maker - 대량 이미지를 PDF로 변환하는 웹 애플리케이션
"""

import io
import os
import shutil
import streamlit as st
from PIL import Image
from natsort import natsorted

# NotebookLM 최적화 기본값
NOTEBOOKLM_MAX_WIDTH = 1200   # 텍스트 인식 가능한 적정 해상도
NOTEBOOKLM_QUALITY = 70       # OCR 가독성 유지하면서 압축
NOTEBOOKLM_MAX_MB = 200       # NotebookLM 소스 파일 최대 용량(MB)

# Tesseract OCR 설정
TESSERACT_PATH = r'C:\Program Files\Tesseract-OCR\tesseract.exe'


def check_tesseract() -> bool:
    """Tesseract OCR 설치 여부 확인"""
    if os.path.exists(TESSERACT_PATH):
        return True
    # PATH에서 찾기
    return shutil.which('tesseract') is not None


def setup_tesseract():
    """Tesseract 경로 설정"""
    import pytesseract
    if os.path.exists(TESSERACT_PATH):
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH


def convert_to_rgb(image: Image.Image) -> Image.Image:
    """PNG(RGBA) 이미지를 PDF 호환 RGB로 변환"""
    if image.mode in ('RGBA', 'LA', 'P'):
        # 투명 배경을 흰색으로 변환
        background = Image.new('RGB', image.size, (255, 255, 255))
        if image.mode == 'P':
            image = image.convert('RGBA')
        if image.mode in ('RGBA', 'LA'):
            background.paste(image, mask=image.split()[-1])  # 알파 채널을 마스크로 사용
        return background
    elif image.mode != 'RGB':
        return image.convert('RGB')
    return image


def compress_image(image: Image.Image, max_width: int, quality: int) -> Image.Image:
    """이미지를 리사이즈하고 JPEG 압축하여 용량 줄이기"""
    # 가로폭 제한 (비율 유지)
    if image.width > max_width:
        ratio = max_width / image.width
        new_size = (max_width, int(image.height * ratio))
        image = image.resize(new_size, Image.LANCZOS)
    
    # JPEG 압축 적용 (메모리 내에서)
    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', quality=quality, optimize=True)
    buffer.seek(0)
    return Image.open(buffer)


def process_images_to_pdf(uploaded_files: list, progress_bar, status_text,
                          compress: bool = False,
                          max_width: int = NOTEBOOKLM_MAX_WIDTH,
                          quality: int = NOTEBOOKLM_QUALITY) -> bytes:
    """업로드된 이미지들을 PDF로 변환"""
    images = []
    errors = []
    total = len(uploaded_files)
    
    for idx, uploaded_file in enumerate(uploaded_files):
        try:
            # 진행률 업데이트
            progress = (idx + 1) / total
            progress_bar.progress(progress)
            action = "압축 및 처리" if compress else "처리"
            status_text.text(f"{action} 중... {idx + 1}/{total} - {uploaded_file.name}")
            
            # 이미지 열기 및 RGB 변환
            img = Image.open(uploaded_file)
            img = convert_to_rgb(img)
            
            # 압축 적용
            if compress:
                img = compress_image(img, max_width, quality)
            
            images.append(img)
            
        except Exception as e:
            errors.append(f"❌ {uploaded_file.name}: {str(e)}")
            continue
    
    if errors:
        st.warning("일부 이미지 처리 중 오류 발생:")
        for error in errors:
            st.text(error)
    
    if not images:
        return None
    
    # PDF 생성
    status_text.text("PDF 파일 생성 중...")
    pdf_buffer = io.BytesIO()
    
    # 첫 번째 이미지에 나머지 이미지들을 append
    first_image = images[0]
    remaining_images = images[1:] if len(images) > 1 else []
    
    first_image.save(
        pdf_buffer,
        format='PDF',
        save_all=True,
        append_images=remaining_images,
        resolution=100.0
    )
    
    pdf_buffer.seek(0)
    status_text.text("✅ PDF 생성 완료!")
    
    return pdf_buffer.getvalue()


def process_images_to_searchable_pdf(uploaded_files: list, progress_bar, status_text,
                                      compress: bool = False,
                                      max_width: int = NOTEBOOKLM_MAX_WIDTH,
                                      quality: int = NOTEBOOKLM_QUALITY,
                                      ocr_lang: str = 'kor+eng') -> bytes:
    """업로드된 이미지들을 OCR 처리하여 텍스트 검색 가능한 PDF로 변환"""
    import pytesseract
    from pypdf import PdfWriter, PdfReader
    
    setup_tesseract()
    
    writer = PdfWriter()
    errors = []
    total = len(uploaded_files)
    
    for idx, uploaded_file in enumerate(uploaded_files):
        try:
            # 진행률 업데이트
            progress = (idx + 1) / total
            progress_bar.progress(progress)
            status_text.text(f"OCR 처리 중... {idx + 1}/{total} - {uploaded_file.name}")
            
            # 이미지 열기 및 RGB 변환
            img = Image.open(uploaded_file)
            img = convert_to_rgb(img)
            
            # 압축 적용
            if compress:
                img = compress_image(img, max_width, quality)
            
            # pytesseract로 검색 가능한 PDF 페이지 생성
            pdf_bytes = pytesseract.image_to_pdf_or_hocr(
                img, lang=ocr_lang, extension='pdf'
            )
            
            # PdfReader로 읽어서 Writer에 추가
            reader = PdfReader(io.BytesIO(pdf_bytes))
            for page in reader.pages:
                writer.add_page(page)
            
        except Exception as e:
            errors.append(f"❌ {uploaded_file.name}: {str(e)}")
            continue
    
    if errors:
        st.warning("일부 이미지 처리 중 오류 발생:")
        for error in errors:
            st.text(error)
    
    if len(writer.pages) == 0:
        return None
    
    # 최종 PDF 출력
    status_text.text("PDF 파일 병합 중...")
    pdf_buffer = io.BytesIO()
    writer.write(pdf_buffer)
    pdf_buffer.seek(0)
    status_text.text("✅ OCR PDF 생성 완료!")
    
    return pdf_buffer.getvalue()


def main():
    # 페이지 설정
    st.set_page_config(
        page_title="PDF Book Maker",
        page_icon="📚",
        layout="wide"
    )
    
    # 커스텀 CSS
    st.markdown("""
    <style>
        .main-header {
            text-align: center;
            padding: 1rem 0;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 10px;
            margin-bottom: 2rem;
        }
        .main-header h1 {
            color: white;
            font-size: 2.5rem;
            margin: 0;
        }
        .main-header p {
            color: rgba(255,255,255,0.9);
            font-size: 1.1rem;
            margin-top: 0.5rem;
        }
        .stProgress > div > div > div > div {
            background: linear-gradient(90deg, #667eea, #764ba2);
        }
        .file-count-box {
            background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
            padding: 1.5rem;
            border-radius: 10px;
            text-align: center;
            color: white;
        }
        .file-count-box h2 {
            margin: 0;
            font-size: 3rem;
        }
        .file-count-box p {
            margin: 0.5rem 0 0 0;
            font-size: 1rem;
            opacity: 0.9;
        }
    </style>
    """, unsafe_allow_html=True)
    
    # 헤더
    st.markdown("""
    <div class="main-header">
        <h1>📚 PDF Book Maker</h1>
        <p>대량의 이미지를 하나의 PDF 책으로 만들어보세요</p>
    </div>
    """, unsafe_allow_html=True)
    
    # 사이드바 - 사용 안내 & 압축 설정
    with st.sidebar:
        st.header("📖 사용 안내")
        st.markdown("""
        **1. 이미지 업로드**
        - JPG, PNG, WEBP 형식 지원
        - 300장 이상 대용량 처리 가능
        
        **2. 자동 정렬**
        - 파일명의 숫자 순서대로 자동 정렬
        - 예: 1.jpg → 2.jpg → 10.jpg → 100.jpg
        
        **3. PDF 변환**
        - 버튼 클릭 한 번으로 변환
        - 진행률 실시간 확인
        
        **4. 다운로드**
        - 변환 완료 후 즉시 다운로드
        """)
        
        st.divider()
        
        # 압축 설정
        st.header("🗜️ NotebookLM 최적화 압축")
        compress_enabled = st.checkbox(
            "PDF 압축 활성화",
            value=True,
            help="NotebookLM이 텍스트를 인식할 수 있는 수준으로 이미지를 압축합니다."
        )
        
        if compress_enabled:
            st.caption(f"📏 최대 가로폭: {NOTEBOOKLM_MAX_WIDTH}px")
            st.caption(f"🎨 JPEG 품질: {NOTEBOOKLM_QUALITY}%")
            st.caption(f"📦 NotebookLM 최대 용량: {NOTEBOOKLM_MAX_MB}MB")
            st.info("💡 텍스트가 선명하게 보이면서 용량을 최소화하는 설정입니다.")
        else:
            st.caption("원본 해상도로 PDF를 생성합니다.")
        
        st.divider()
        
        # OCR 설정
        st.header("🔍 OCR 텍스트 인식")
        tesseract_installed = check_tesseract()
        
        if tesseract_installed:
            ocr_enabled = st.checkbox(
                "OCR 활성화 (텍스트 검색 가능 PDF)",
                value=False,
                help="이미지에서 텍스트를 추출하여 검색 가능한 PDF를 생성합니다. 처리 시간이 길어집니다."
            )
            
            if ocr_enabled:
                ocr_lang = st.selectbox(
                    "OCR 인식 언어",
                    options=['kor+eng', 'eng', 'kor'],
                    format_func=lambda x: {
                        'kor+eng': '🇰🇷 한국어 + 🇺🇸 영어 (권장)',
                        'eng': '🇺🇸 영어만',
                        'kor': '🇰🇷 한국어만'
                    }[x],
                    help="이미지에 포함된 텍스트의 언어를 선택하세요."
                )
                st.caption("⏱️ OCR 처리는 이미지당 수 초가 소요됩니다.")
                st.info("💡 PDF에서 Ctrl+F로 텍스트 검색이 가능해집니다.")
            else:
                ocr_lang = 'kor+eng'
        else:
            ocr_enabled = False
            ocr_lang = 'kor+eng'
            st.warning(
                "⚠️ Tesseract OCR이 설치되지 않았습니다.\n\n"
                "설치 명령어:\n"
                "`winget install UB-Mannheim.TesseractOCR`"
            )
        
        st.divider()
        st.caption("💡 팁: 파일명에 숫자를 포함하면 자동으로 올바른 순서로 정렬됩니다.")
    
    # 메인 컨텐츠
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("📁 이미지 파일 업로드")
        uploaded_files = st.file_uploader(
            "이미지 파일들을 드래그하거나 클릭하여 선택하세요",
            type=['jpg', 'jpeg', 'png', 'webp'],
            accept_multiple_files=True,
            help="JPG, PNG, WEBP 형식을 지원합니다. 파일명에 포함된 숫자 순서대로 정렬됩니다."
        )
    
    with col2:
        if uploaded_files:
            st.markdown(f"""
            <div class="file-count-box">
                <h2>{len(uploaded_files)}</h2>
                <p>개의 이미지 파일</p>
            </div>
            """, unsafe_allow_html=True)
        else:
            st.info("이미지를 업로드해주세요")
    
    # 파일이 업로드된 경우
    if uploaded_files:
        # 파일명 기준 자연 정렬
        sorted_files = natsorted(uploaded_files, key=lambda x: x.name)
        
        st.divider()
        
        # 정렬된 파일 목록 표시
        with st.expander(f"📋 정렬된 파일 목록 보기 ({len(sorted_files)}개)", expanded=False):
            # 3열로 파일명 표시
            cols = st.columns(3)
            for idx, file in enumerate(sorted_files):
                with cols[idx % 3]:
                    st.text(f"{idx + 1}. {file.name}")
        
        st.divider()
        
        # PDF 파일명 입력
        col1, col2 = st.columns([3, 1])
        with col1:
            pdf_filename = st.text_input(
                "PDF 파일명",
                value="my_book",
                help="저장될 PDF 파일의 이름을 입력하세요 (.pdf는 자동 추가)"
            )
        
        with col2:
            st.write("")  # 간격 맞추기
            st.write("")
            convert_button = st.button(
                "🚀 PDF 변환 시작",
                type="primary",
                use_container_width=True
            )
        
        # 변환 실행
        if convert_button:
            if len(sorted_files) == 0:
                st.error("⚠️ 업로드된 이미지가 없습니다.")
            else:
                st.subheader("⚙️ 변환 진행 중...")
                
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                spinner_text = "OCR 처리 및 PDF 생성 중..." if ocr_enabled else "이미지를 처리하고 있습니다..."
                with st.spinner(spinner_text):
                    if ocr_enabled:
                        pdf_data = process_images_to_searchable_pdf(
                            sorted_files, progress_bar, status_text,
                            compress=compress_enabled,
                            ocr_lang=ocr_lang
                        )
                    else:
                        pdf_data = process_images_to_pdf(
                            sorted_files, progress_bar, status_text,
                            compress=compress_enabled
                        )
                
                if pdf_data:
                    # 파일 크기 계산 및 표시
                    file_size_mb = len(pdf_data) / (1024 * 1024)
                    
                    if file_size_mb > NOTEBOOKLM_MAX_MB:
                        st.warning(
                            f"⚠️ PDF 크기가 **{file_size_mb:.1f}MB**로 "
                            f"NotebookLM 제한({NOTEBOOKLM_MAX_MB}MB)을 초과합니다. "
                            f"압축을 활성화하거나 이미지 수를 줄여보세요."
                        )
                    
                    st.success(
                        f"🎉 {len(sorted_files)}장의 이미지가 PDF로 변환되었습니다! "
                        f"(📦 {file_size_mb:.1f}MB)"
                    )
                    
                    # 다운로드 버튼
                    st.download_button(
                        label=f"📥 PDF 다운로드 ({file_size_mb:.1f}MB)",
                        data=pdf_data,
                        file_name=f"{pdf_filename}.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True
                    )
                else:
                    st.error("⚠️ PDF 변환에 실패했습니다. 이미지 파일을 확인해주세요.")
    
    else:
        # 업로드 전 안내
        st.markdown("""
        <div style="text-align: center; padding: 3rem; background: rgba(102, 126, 234, 0.1); border-radius: 10px; border: 2px dashed rgba(102, 126, 234, 0.3);">
            <h3 style="color: #667eea;">👆 위에서 이미지 파일을 업로드하세요</h3>
            <p style="color: #888;">JPG, PNG, WEBP 형식의 이미지를 여러 장 선택할 수 있습니다</p>
        </div>
        """, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
