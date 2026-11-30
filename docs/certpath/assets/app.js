(function () {
  const dataset = window.CERTPATH_DATASET;
  if (!dataset || !Array.isArray(dataset.certifications)) {
    throw new Error("CertPath certification dataset is unavailable.");
  }
  const data = {
    categories: dataset.categories,
    certifications: dataset.certifications.map(cert => {
      const legacyCredits = cert.academicCreditRecognition?.legacyValues;
      return {
        id: cert.id,
        name: cert.names.ko,
        nameEn: cert.names.en,
        officialQualificationCode: cert.officialQualificationCode,
        category: cert.classification.category,
        field: cert.classification.subcategory,
        jobClassificationNumber: cert.classification.legacyJobClassificationNumber,
        type: cert.qualification.type,
        status: cert.status,
        juniorCredit: legacyCredits?.associateDegree ?? null,
        bachelorCredit: legacyCredits?.bachelorDegree ?? null,
        creditVerificationStatus: legacyCredits?.verificationStatus ?? "not_verified",
        legacyUrl: cert.legacy.url,
        featured: Boolean(cert.featured)
      };
    })
  };
  window.CERTPATH_DATA = data;
  const iconPaths = {
    search: '<circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path>',
    bolt: '<path d="M13 2 4.5 13H11l-1 9L19.5 11H13l0-9Z"></path>',
    code: '<path d="m8 9-4 3 4 3M16 9l4 3-4 3M14 5l-4 14"></path>',
    chart: '<path d="M4 19V9M10 19V5M16 19v-7M22 19H2"></path>',
    building: '<path d="M4 21V5l8-3 8 3v16M9 9h1M14 9h1M9 13h1M14 13h1M9 17h6"></path>',
    shield: '<path d="M12 22s8-3 8-10V5l-8-3-8 3v7c0 7 8 10 8 10Z"></path><path d="m9 12 2 2 4-4"></path>',
    settings: '<circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.6v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"></path>',
    database: '<ellipse cx="12" cy="5" rx="8" ry="3"></ellipse><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7"></path>',
    truck: '<path d="M3 6h11v11H3zM14 10h4l3 3v4h-7z"></path><circle cx="7" cy="18" r="2"></circle><circle cx="18" cy="18" r="2"></circle>',
    grid: '<rect x="3" y="3" width="7" height="7" rx="1"></rect><rect x="14" y="3" width="7" height="7" rx="1"></rect><rect x="3" y="14" width="7" height="7" rx="1"></rect><rect x="14" y="14" width="7" height="7" rx="1"></rect>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"></path>',
    check: '<path d="m5 12 4 4L19 6"></path>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"></path>',
    close: '<path d="m6 6 12 12M18 6 6 18"></path>',
    compare: '<path d="M8 3v18M16 3v18M3 8h10M11 16h10"></path>',
    book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5v14Z"></path><path d="M8 7h8M8 11h6"></path>',
    external: '<path d="M15 3h6v6M10 14 21 3M18 13v7a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h7"></path>'
  };

  window.icon = function (name, className) {
    return '<svg class="' + (className || "icon") + '" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + iconPaths[name] + "</svg>";
  };

  const base = document.body.dataset.base || ".";
  const current = document.body.dataset.page || "home";
  const header = document.querySelector("[data-header]");
  if (header) {
    const links = [
      ["home", "홈", base + "/index.html"],
      ["explorer", "자격증 탐색", base + "/explorer.html"],
      ["compare", "자격증 비교", base + "/comparison.html"],
      ["credit", "학점은행제", base + "/index.html#credit-bank"],
      ["guides", "취득 가이드", base + "/index.html#guides"]
    ];
    header.innerHTML =
      '<a class="skip-link" href="#main">본문으로 바로가기</a>' +
      '<div class="header-inner"><a class="logo" href="' + base + '/index.html" aria-label="CertPath 홈"><span class="logo-mark">' + icon("check") + '</span><span>CertPath</span></a>' +
      '<nav class="desktop-nav" aria-label="주요 메뉴">' + links.map(l => '<a class="' + (current === l[0] ? "active" : "") + '" href="' + l[2] + '">' + l[1] + "</a>").join("") + '</nav>' +
      '<div class="header-actions"><a class="search-link" href="' + base + '/explorer.html" aria-label="자격증 검색">' + icon("search") + '</a><button class="menu-button" type="button" aria-label="메뉴 열기" aria-expanded="false">' + icon("menu") + '</button></div></div>' +
      '<nav class="mobile-nav" aria-label="모바일 메뉴">' + links.map(l => '<a href="' + l[2] + '">' + l[1] + "</a>").join("") + "</nav>";
    const menu = header.querySelector(".menu-button");
    const mobileNav = header.querySelector(".mobile-nav");
    menu.addEventListener("click", () => {
      const open = mobileNav.classList.toggle("open");
      menu.setAttribute("aria-expanded", String(open));
      menu.setAttribute("aria-label", open ? "메뉴 닫기" : "메뉴 열기");
      menu.innerHTML = icon(open ? "close" : "menu");
    });
  }

  const footer = document.querySelector("[data-footer]");
  if (footer) {
    footer.innerHTML = '<div class="footer-inner"><div class="footer-brand"><a class="logo logo-light" href="' + base + '/index.html"><span class="logo-mark">' + icon("check") + '</span><span>CertPath</span></a><p>자격증 선택에 필요한 정보를 더 쉽고 명확하게.</p><p class="source-note">제공 정보는 참고용이며, 원서 접수 전 반드시 공식 기관의 최신 공고를 확인하세요.</p></div><div class="footer-links"><div><strong>서비스</strong><a href="' + base + '/index.html#about">서비스 소개</a><a href="' + base + '/explorer.html">자격증 탐색</a><a href="' + base + '/comparison.html">자격증 비교</a></div><div><strong>안내</strong><a href="#privacy">개인정보처리방침</a><a href="#terms">이용약관</a><a href="mailto:hello@example.com">문의하기</a><a href="' + base + '/certifications/jeongi-gisa.html#sources">정보 출처</a></div></div></div><div class="footer-bottom"><span>© 2026 CertPath. 임시 브랜드명입니다.</span><span>정보 최종 검증은 공식 기관에서 확인해 주세요.</span></div>';
  }

  function getComparison() {
    try { return JSON.parse(localStorage.getItem("certpathComparison") || "[]"); }
    catch (_) { return []; }
  }
  function setComparison(ids) {
    localStorage.setItem("certpathComparison", JSON.stringify(ids));
    document.dispatchEvent(new CustomEvent("comparisonchange"));
  }
  window.toggleComparison = function (id) {
    const ids = getComparison();
    if (ids.includes(id)) setComparison(ids.filter(item => item !== id));
    else if (ids.length < 3) setComparison(ids.concat(id));
    else {
      const notice = document.querySelector("[data-toast]");
      if (notice) {
        notice.textContent = "자격증은 최대 3개까지 비교할 수 있어요.";
        notice.classList.add("show");
        setTimeout(() => notice.classList.remove("show"), 2400);
      }
    }
  };
  window.getComparison = getComparison;
  window.certDetailUrl = function (cert) {
    return base + "/certifications/" + encodeURIComponent(cert.id) + ".html";
  };

  window.renderCertCard = function (cert) {
    const selected = getComparison().includes(cert.id);
    const creditLabel = cert.creditVerificationStatus === "legacy_unverified" ? "기존 학점 자료 · 미검증" : "학점 정보 확인 필요";
    return '<article class="cert-card"><div class="cert-card-top"><div><span class="eyebrow">' + cert.category + ' · ' + cert.field + '</span><h3>' + cert.name + '</h3></div><span class="type-badge">' + cert.type + '</span></div><div class="cert-meta"><span>' + (cert.status === "active" ? '<i class="status-dot"></i>시행 중' : '<i class="status-dot muted"></i>폐지') + '</span><span>' + creditLabel + '</span></div><div class="cert-actions"><a class="button button-secondary" href="' + window.certDetailUrl(cert) + '">상세 정보</a><button class="button button-ghost compare-button ' + (selected ? "selected" : "") + '" type="button" data-compare="' + cert.id + '">' + icon(selected ? "check" : "compare") + (selected ? "비교에 담김" : "비교에 담기") + '</button></div></article>';
  };

  document.addEventListener("click", event => {
    const button = event.target.closest("[data-compare]");
    if (button) {
      toggleComparison(button.dataset.compare);
      if (window.refreshPage) window.refreshPage();
    }
  });
})();
