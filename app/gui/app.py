"""브라우저 기반 회의실 GUI."""

from __future__ import annotations

import asyncio
import json
import threading
import webbrowser
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, quote, urlparse

from app.agents.factory import AGENT_META, create_all_agents
from app.config.loader import (
    apply_overrides,
    load_config,
    save_provider_api_keys,
)
from app.orchestration.engine import OrchestrationEngine
from app.projects.store import ProjectStore
from app.providers.registry import create_client
from app.schemas.config import AppConfig, ProviderConfig, ProviderType
from app.schemas.output import ReferenceSource
from app.utils.file_saver import default_output_dir, sanitize_name, save_outputs
from app.utils.logger import setup_logger


HTML = """<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Plan Team Control Room</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
    :root {
      --bg: #f4efe7;
      --panel: rgba(255,252,247,.88);
      --line: #d7c8b7;
      --ink: #171411;
      --muted: #6d645a;
      --accent: #0d5c63;
      --accent-2: #bd632f;
      --ok: #1f7a45;
      --warn: #b75d1c;
      --err: #a33131;
      --shadow: rgba(49, 31, 12, .12);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      color: var(--ink);
      font-family: 'IBM Plex Sans', sans-serif;
      background:
        radial-gradient(circle at top left, rgba(13,92,99,.10), transparent 22%),
        radial-gradient(circle at right 15%, rgba(189,99,47,.12), transparent 24%),
        linear-gradient(180deg, #fbf7f0 0%, var(--bg) 100%);
    }
    button, input, textarea { font: inherit; }
    button {
      border: 0;
      border-radius: 14px;
      padding: 12px 16px;
      cursor: pointer;
      font-weight: 600;
    }
    button:disabled { opacity: .55; cursor: default; }
    input, textarea {
      width: 100%;
      border: 1px solid var(--line);
      background: #fffdfa;
      border-radius: 14px;
      padding: 12px 14px;
      color: var(--ink);
    }
    textarea { min-height: 132px; resize: vertical; line-height: 1.55; }
    .shell {
      max-width: 1520px;
      margin: 0 auto;
      padding: 20px;
      display: grid;
      gap: 18px;
    }
    .hero {
      background: linear-gradient(135deg, rgba(13,92,99,.96), rgba(14,42,74,.95));
      color: #f7f8f8;
      border-radius: 28px;
      padding: 24px;
      box-shadow: 0 22px 48px rgba(14,42,74,.22);
      display: grid;
      grid-template-columns: 1.5fr 1fr;
      gap: 20px;
    }
    .eyebrow {
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: .16em;
      opacity: .72;
      margin-bottom: 10px;
    }
    .hero h1 {
      margin: 0 0 10px;
      font-size: clamp(32px, 4vw, 48px);
      line-height: 1.02;
    }
    .hero p {
      margin: 0;
      max-width: 720px;
      line-height: 1.6;
      color: rgba(247,248,248,.84);
    }
    .hero-metrics {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 12px;
    }
    .metric {
      background: rgba(255,255,255,.08);
      border: 1px solid rgba(255,255,255,.10);
      border-radius: 18px;
      padding: 16px;
    }
    .metric span {
      display: block;
      font-size: 12px;
      letter-spacing: .08em;
      text-transform: uppercase;
      opacity: .72;
      margin-bottom: 10px;
    }
    .metric strong {
      display: block;
      font-size: 24px;
      line-height: 1.15;
    }
    .layout {
      display: grid;
      grid-template-columns: 300px minmax(0, 1fr) 320px;
      gap: 18px;
      align-items: start;
    }
    .card {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 24px;
      box-shadow: 0 18px 38px var(--shadow);
      backdrop-filter: blur(12px);
    }
    .sidebar, .inspector {
      padding: 18px;
      position: sticky;
      top: 20px;
      max-height: calc(100vh - 40px);
      overflow: auto;
    }
    .main {
      display: grid;
      gap: 18px;
    }
    .stack { display: grid; gap: 14px; }
    .section-title {
      margin: 0 0 12px;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: .1em;
      color: var(--muted);
    }
    .card h2, .card h3 { margin: 0 0 10px; }
    .hint, .meta {
      color: var(--muted);
      font-size: 13px;
      line-height: 1.55;
    }
    .project-list, .history-list, .ref-list, .agent-grid {
      display: grid;
      gap: 10px;
    }
    .collapse-toggle {
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: space-between;
      background: rgba(255,255,255,.72);
      border: 1px solid var(--line);
      color: var(--ink);
      text-align: left;
    }
    .collapse-toggle .meta {
      font-size: 12px;
    }
    .collapse-toggle .arrow {
      font-size: 18px;
      line-height: 1;
      transition: transform .18s ease;
    }
    .collapse-toggle.open .arrow {
      transform: rotate(90deg);
    }
    .collapsible {
      display: none;
      margin-top: 10px;
    }
    .collapsible.open {
      display: grid;
    }
    .project-item, .history-item, .ref-item, .agent-card {
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 12px 13px;
      background: rgba(255,255,255,.64);
      min-width: 0;
      overflow-wrap: anywhere;
      word-break: break-word;
    }
    .ref-list,
    .ref-item {
      min-width: 0;
    }
    .ref-item strong,
    .ref-item .meta {
      display: block;
      overflow-wrap: anywhere;
      word-break: break-word;
    }
    .history-item {
      width: 100%;
      text-align: left;
      cursor: pointer;
    }
    .project-item {
      width: 100%;
      text-align: left;
      background: rgba(255,255,255,.7);
    }
    .project-item.active {
      border-color: var(--accent);
      box-shadow: inset 0 0 0 1px rgba(13,92,99,.22);
      background: rgba(230,245,244,.92);
    }
    .project-actions {
      display: grid;
      gap: 10px;
      margin-top: 12px;
    }
    .primary { background: var(--accent); color: #fff; }
    .secondary { background: #ede4d7; color: var(--ink); }
    .danger { background: var(--err); color: #fff; }
    .warn { background: var(--warn); color: #fff; }
    .control-card { padding: 20px; }
    .form-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 14px;
    }
    .span-2 { grid-column: 1 / -1; }
    .field label {
      display: block;
      margin-bottom: 8px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 600;
      letter-spacing: .08em;
      text-transform: uppercase;
    }
    .button-row {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 2px;
    }
    .status-strip {
      display: grid;
      grid-template-columns: 180px 1fr;
      gap: 16px;
      padding: 20px;
      align-items: center;
      background:
        linear-gradient(135deg, rgba(11,92,99,.08), rgba(189,99,47,.06));
    }
    .status-badge {
      border-radius: 18px;
      padding: 16px;
      background: #fff;
      border: 1px solid var(--line);
    }
    .status-badge span {
      display: block;
      margin-bottom: 8px;
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: .1em;
    }
    .status-badge strong {
      font-size: 22px;
      line-height: 1.15;
    }
    .status-detail {
      display: grid;
      gap: 6px;
    }
    .status-detail strong {
      font-size: 28px;
      line-height: 1.1;
    }
    .pulse {
      display: inline-flex;
      gap: 8px;
      margin-top: 2px;
    }
    .pulse span {
      width: 10px;
      height: 10px;
      border-radius: 999px;
      background: var(--accent);
      opacity: .25;
      animation: bounce 1.1s infinite ease-in-out;
    }
    .pulse span:nth-child(2) { animation-delay: .12s; }
    .pulse span:nth-child(3) { animation-delay: .24s; }
    .pulse.idle span { animation: none; opacity: .18; }
    .agent-card.active {
      border-color: var(--accent);
      background: rgba(232,246,244,.95);
      box-shadow: 0 0 0 2px rgba(13,92,99,.12);
    }
    .agent-card.done {
      border-color: rgba(31,122,69,.34);
      background: rgba(232,246,236,.95);
    }
    .agent-head {
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 10px;
    }
    .agent-avatar {
      width: 44px;
      height: 44px;
      border-radius: 14px;
      display: grid;
      place-items: center;
      background: #efe6da;
      font-size: 24px;
    }
    .agent-role {
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: .08em;
      color: var(--muted);
    }
    .agent-name {
      font-size: 18px;
      font-weight: 700;
    }
    .agent-model {
      color: var(--muted);
      font-size: 13px;
      line-height: 1.5;
    }
    .agent-state {
      margin-top: 10px;
      display: inline-flex;
      padding: 6px 10px;
      border-radius: 999px;
      background: rgba(23,20,17,.07);
      font-size: 13px;
    }
    .preview-card, .feed-card {
      padding: 20px;
      min-width: 0;
    }
    .markdown-preview {
      border: 1px solid var(--line);
      border-radius: 18px;
      background: rgba(255,255,255,.72);
      min-height: 220px;
      min-width: 0;
      max-height: 420px;
      overflow: auto;
      padding: 16px;
      line-height: 1.65;
      font-size: 14px;
      overflow-wrap: anywhere;
      word-break: break-word;
    }
    .markdown-preview h1,
    .markdown-preview h2,
    .markdown-preview h3,
    .markdown-preview h4 { margin: 0 0 12px; }
    .markdown-preview p { margin: 0 0 12px; }
    .markdown-preview ul,
    .markdown-preview ol { margin: 0 0 12px 20px; padding: 0; }
    .markdown-preview pre {
      background: #191714;
      color: #f8f2e8;
      border-radius: 14px;
      padding: 12px;
      overflow: auto;
      font-family: 'IBM Plex Mono', monospace;
      font-size: 12px;
    }
    .markdown-preview code {
      font-family: 'IBM Plex Mono', monospace;
      background: rgba(23,20,17,.08);
      border-radius: 6px;
      padding: 2px 4px;
    }
    .markdown-preview pre code { background: transparent; padding: 0; }
    .markdown-preview a,
    .markdown-preview p,
    .markdown-preview li,
    .markdown-preview blockquote,
    .markdown-preview strong,
    .markdown-preview em,
    .markdown-preview span {
      overflow-wrap: anywhere;
      word-break: break-word;
    }
    .settings-modal {
      position: fixed;
      inset: 0;
      background: rgba(16, 14, 12, .48);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 24px;
      z-index: 30;
    }
    .settings-modal.open { display: flex; }
    .modal-card {
      width: min(760px, 100%);
      background: #fffaf4;
      border-radius: 26px;
      border: 1px solid var(--line);
      box-shadow: 0 24px 64px rgba(32, 21, 10, .22);
      padding: 22px;
      max-height: 88vh;
      overflow: auto;
    }
    .provider-row {
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 16px;
      background: rgba(255,255,255,.72);
      display: grid;
      gap: 10px;
    }
    .provider-status {
      min-height: 20px;
      font-size: 13px;
      line-height: 1.5;
      color: var(--muted);
    }
    .settings-status {
      min-height: 20px;
      font-size: 13px;
      line-height: 1.5;
      color: var(--muted);
    }
    @keyframes bounce {
      0%, 100% { transform: translateY(0); opacity: .18; }
      50% { transform: translateY(-6px); opacity: 1; }
    }
    @media (max-width: 1180px) {
      .layout { grid-template-columns: 1fr; }
      .sidebar, .inspector { position: static; max-height: none; }
      .hero { grid-template-columns: 1fr; }
    }
    @media (max-width: 720px) {
      .shell { padding: 14px; }
      .form-grid { grid-template-columns: 1fr; }
      .status-strip { grid-template-columns: 1fr; }
      .hero { padding: 20px; }
      .metric strong { font-size: 20px; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero">
      <div>
        <div class="eyebrow">Plan Team Control Room</div>
        <h1 id="heroProject">default</h1>
        <p>회의 시작, API 저장, 연결 테스트, 결과 미리보기, 프로젝트 이력을 한 화면에서 다루는 단순한 운영 화면입니다.</p>
      </div>
      <div class="hero-metrics">
        <div class="metric">
          <span>상태</span>
          <strong id="statusText">대기 중</strong>
        </div>
        <div class="metric">
          <span>현재 라운드</span>
          <strong id="roundText">없음</strong>
        </div>
        <div class="metric">
          <span>출력 폴더</span>
          <strong id="heroOutput">~/Downloads</strong>
        </div>
        <div class="metric">
          <span>마지막 저장</span>
          <strong id="exportText">없음</strong>
        </div>
      </div>
    </section>

    <section class="layout">
      <aside class="card sidebar">
        <div class="section-title">Projects</div>
        <h3>프로젝트</h3>
        <p class="hint">프로젝트 이름 없이도 바로 실행할 수 있습니다. 필요하면 나중에 프로젝트를 따로 만들어도 됩니다.</p>
        <div class="project-actions">
          <button class="primary" type="button" id="createProjectBtn">현재 이름으로 프로젝트 만들기</button>
          <button class="secondary" type="button" id="settingsBtn">API 설정 열기</button>
        </div>
        <div class="project-list" id="projectList" style="margin-top:14px;"></div>
      </aside>

      <main class="main">
        <section class="card control-card">
          <div class="section-title">Run Control</div>
          <h2>회의 제어</h2>
          <form id="runForm" class="form-grid">
            <div class="field">
              <label for="projectName">프로젝트 이름</label>
              <input id="projectName" name="project_name" placeholder="비워두면 default" />
            </div>
            <div class="field">
              <label for="outputDir">출력 폴더</label>
              <input id="outputDir" name="output_dir" placeholder="기본값: ~/Downloads" />
            </div>
            <div class="field">
              <label for="discussionRounds">토론 라운드</label>
              <input id="discussionRounds" name="discussion_rounds" placeholder="비우면 자동 판단 (1-5)" />
            </div>
            <div class="field">
              <label for="criticRounds">비평 라운드</label>
              <input id="criticRounds" name="critic_rounds" placeholder="비우면 자동 판단 (1-5)" />
            </div>
            <div class="field span-2">
              <label for="topic">회의 주제</label>
              <input id="topic" name="topic" placeholder="예: 쿠버네티스 런타임 SBOM 발표자료 구성" />
            </div>
            <div class="field span-2">
              <label for="brief">브리프</label>
              <textarea id="brief" name="brief" placeholder="목표, 제약, 타깃, 기대 산출물"></textarea>
            </div>
            <div class="field span-2">
              <div class="button-row">
                <button class="primary" type="submit" id="runBtn">회의 시작</button>
                <button class="danger" type="button" id="stopBtn" disabled>중지</button>
                <button class="secondary" type="button" id="exportMdBtn" disabled>Markdown 저장</button>
                <button class="warn" type="button" id="exportJsonBtn" disabled>JSON 저장</button>
              </div>
            </div>
          </form>
        </section>

        <section class="card status-strip">
          <div class="status-badge">
            <span>Current Round</span>
            <strong id="tableRound">준비 중</strong>
          </div>
          <div class="status-detail">
            <strong id="tableStatus">회의를 시작하면 이 영역에 현재 진행 상태가 표시됩니다.</strong>
            <div class="meta" id="tableNote">실행 버튼을 누르면 터미널 로그와 화면 상태가 즉시 바뀌어야 정상입니다.</div>
            <div class="pulse idle" id="tablePulse"><span></span><span></span><span></span></div>
          </div>
        </section>

        <section class="card feed-card">
          <div class="section-title">Agent Status</div>
          <h3>참여 에이전트</h3>
          <div class="agent-grid" id="agentGrid"></div>
        </section>

        <section class="card preview-card">
          <div class="section-title">Result Preview</div>
          <h3>최종 결과 미리보기</h3>
          <div class="markdown-preview" id="markdownPreview">아직 생성된 Markdown 결과가 없습니다.</div>
        </section>
      </main>

      <aside class="card inspector">
        <div class="stack">
          <section>
            <div class="section-title">References</div>
            <button class="collapse-toggle" type="button" id="referenceToggleBtn">
              <span>
                <strong>자동 조사 레퍼런스</strong>
                <span class="meta" id="referenceSummary">접힘</span>
              </span>
              <span class="arrow">›</span>
            </button>
            <div class="ref-list collapsible" id="referenceList"></div>
          </section>
          <section>
            <div class="section-title">History</div>
            <h3>프로젝트 이력</h3>
            <div class="history-list" id="historyList"></div>
          </section>
        </div>
      </aside>
    </section>
  </div>

  <div class="settings-modal" id="settingsModal">
    <div class="modal-card">
      <div class="section-title">API Settings</div>
      <h3>키 저장 및 연결 테스트</h3>
      <p class="hint">입력값으로 바로 health check를 실행할 수 있고, 저장 시 로컬 설정 파일에 반영됩니다.</p>
      <form id="settingsForm" class="stack" style="margin-top:14px;">
        <div class="provider-row">
          <div>
            <label for="openaiApiKey">OpenAI API Key</label>
            <input id="openaiApiKey" name="openai_api_key" type="password" placeholder="sk-..." />
          </div>
          <div class="button-row">
            <button class="secondary" type="button" id="checkOpenAIBtn">OpenAI 연결 테스트</button>
          </div>
          <div class="provider-status" id="openaiHealthStatus"></div>
        </div>
        <div class="provider-row">
          <div>
            <label for="anthropicApiKey">Claude API Key</label>
            <input id="anthropicApiKey" name="anthropic_api_key" type="password" placeholder="sk-ant-..." />
          </div>
          <div class="button-row">
            <button class="secondary" type="button" id="checkAnthropicBtn">Claude 연결 테스트</button>
          </div>
          <div class="provider-status" id="anthropicHealthStatus"></div>
        </div>
        <div class="settings-status" id="settingsStatus"></div>
        <div class="button-row">
          <button class="primary" type="submit" id="saveSettingsBtn">저장</button>
          <button class="secondary" type="button" id="cancelSettingsBtn">닫기</button>
        </div>
      </form>
    </div>
  </div>

  <script>
    const els = {
      runForm: document.getElementById("runForm"),
      settingsForm: document.getElementById("settingsForm"),
      projectName: document.getElementById("projectName"),
      outputDir: document.getElementById("outputDir"),
      discussionRounds: document.getElementById("discussionRounds"),
      criticRounds: document.getElementById("criticRounds"),
      topic: document.getElementById("topic"),
      brief: document.getElementById("brief"),
      heroProject: document.getElementById("heroProject"),
      heroOutput: document.getElementById("heroOutput"),
      statusText: document.getElementById("statusText"),
      roundText: document.getElementById("roundText"),
      projectList: document.getElementById("projectList"),
      createProjectBtn: document.getElementById("createProjectBtn"),
      referenceList: document.getElementById("referenceList"),
      referenceToggleBtn: document.getElementById("referenceToggleBtn"),
      referenceSummary: document.getElementById("referenceSummary"),
      historyList: document.getElementById("historyList"),
      markdownPreview: document.getElementById("markdownPreview"),
      exportText: document.getElementById("exportText"),
      tableRound: document.getElementById("tableRound"),
      tableStatus: document.getElementById("tableStatus"),
      tableNote: document.getElementById("tableNote"),
      tablePulse: document.getElementById("tablePulse"),
      settingsBtn: document.getElementById("settingsBtn"),
      runBtn: document.getElementById("runBtn"),
      stopBtn: document.getElementById("stopBtn"),
      exportMdBtn: document.getElementById("exportMdBtn"),
      exportJsonBtn: document.getElementById("exportJsonBtn"),
      settingsModal: document.getElementById("settingsModal"),
      openaiApiKey: document.getElementById("openaiApiKey"),
      anthropicApiKey: document.getElementById("anthropicApiKey"),
      openaiHealthStatus: document.getElementById("openaiHealthStatus"),
      anthropicHealthStatus: document.getElementById("anthropicHealthStatus"),
      settingsStatus: document.getElementById("settingsStatus"),
      saveSettingsBtn: document.getElementById("saveSettingsBtn"),
      cancelSettingsBtn: document.getElementById("cancelSettingsBtn"),
      checkOpenAIBtn: document.getElementById("checkOpenAIBtn"),
      checkAnthropicBtn: document.getElementById("checkAnthropicBtn"),
      agentGrid: document.getElementById("agentGrid")
    };
    const dirtyFields = new Set();

    async function getJson(url, options) {
      const response = await fetch(url, options);
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.message || `요청 실패 (${response.status})`);
      }
      return data;
    }

    function setSettingsStatus(message, isError = false) {
      els.settingsStatus.textContent = message || "";
      els.settingsStatus.style.color = isError ? "var(--err)" : "var(--ok)";
    }

    function setProviderHealthStatus(providerType, message, isError = false) {
      const target = providerType === "openai" ? els.openaiHealthStatus : els.anthropicHealthStatus;
      target.textContent = message || "";
      target.style.color = isError ? "var(--err)" : "var(--ok)";
    }

    function openSettings() {
      els.settingsModal.classList.add("open");
    }

    function closeSettings() {
      els.settingsModal.classList.remove("open");
    }

    function syncFieldValue(element, value, key) {
      if (dirtyFields.has(key)) return;
      const next = value || "";
      if (element.value !== next) {
        element.value = next;
      }
    }

    function bindDirtyField(element, key) {
      element.addEventListener("input", () => dirtyFields.add(key));
    }

    function avatarForAgent(name) {
      return {
        manager: "🧑‍💼",
        researcher: "🧑‍🔬",
        strategist: "🧑‍💻",
        critic: "🧑‍⚖️",
        synthesizer: "🧑‍🏫"
      }[name] || "🧠";
    }

    function escapeHtml(text) {
      return (text || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
    }

    function renderInlineMarkdown(text) {
      let html = escapeHtml(text);
      html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
      html = html.replace(/\\*\\*([^*]+)\\*\\*/g, "<strong>$1</strong>");
      html = html.replace(/\\*([^*]+)\\*/g, "<em>$1</em>");
      return html;
    }

    function markdownToHtml(markdown) {
      if (!markdown) return "아직 생성된 Markdown 결과가 없습니다.";
      const lines = markdown.replace(/\\r\\n/g, "\\n").split("\\n");
      const html = [];
      let inCode = false;
      let codeLines = [];
      let listType = "";

      function closeList() {
        if (listType) {
          html.push(listType === "ol" ? "</ol>" : "</ul>");
          listType = "";
        }
      }

      function flushCode() {
        if (!inCode) return;
        html.push(`<pre><code>${escapeHtml(codeLines.join("\\n"))}</code></pre>`);
        inCode = false;
        codeLines = [];
      }

      for (const line of lines) {
        if (line.trim().startsWith("```")) {
          closeList();
          if (inCode) flushCode();
          else inCode = true;
          continue;
        }
        if (inCode) {
          codeLines.push(line);
          continue;
        }
        if (!line.trim()) {
          closeList();
          continue;
        }
        const heading = line.match(/^(#{1,4})\\s+(.*)$/);
        const ordered = line.match(/^\\d+\\.\\s+(.*)$/);
        const unordered = line.match(/^[-*]\\s+(.*)$/);
        if (heading) {
          closeList();
          html.push(`<h${heading[1].length}>${renderInlineMarkdown(heading[2])}</h${heading[1].length}>`);
        } else if (ordered) {
          if (listType !== "ol") {
            closeList();
            listType = "ol";
            html.push("<ol>");
          }
          html.push(`<li>${renderInlineMarkdown(ordered[1])}</li>`);
        } else if (unordered) {
          if (listType !== "ul") {
            closeList();
            listType = "ul";
            html.push("<ul>");
          }
          html.push(`<li>${renderInlineMarkdown(unordered[1])}</li>`);
        } else {
          closeList();
          html.push(`<p>${renderInlineMarkdown(line)}</p>`);
        }
      }
      closeList();
      flushCode();
      return html.join("");
    }

    function renderProjects(projects, selected) {
      els.projectList.innerHTML = "";
      if (!projects.length) {
        els.projectList.innerHTML = '<div class="meta">아직 생성된 프로젝트가 없습니다.</div>';
        return;
      }
      projects.forEach((project) => {
        const node = document.createElement("button");
        node.type = "button";
        node.className = "project-item" + (project.name === selected ? " active" : "");
        node.innerHTML = `<strong>${project.name}</strong><div class="meta">${project.runs_count} runs</div>`;
        node.addEventListener("click", async () => {
          try {
            await getJson("/api/select-project", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ project_name: project.name })
            });
            dirtyFields.clear();
            refreshState();
          } catch (error) {
            alert(error.message || String(error));
          }
        });
        els.projectList.appendChild(node);
      });
    }

    function renderHistory(runs) {
      els.historyList.innerHTML = "";
      if (!runs.length) {
        els.historyList.innerHTML = '<div class="meta">아직 실행 이력이 없습니다.</div>';
        return;
      }
      runs.forEach((run) => {
        const node = document.createElement("button");
        node.type = "button";
        node.className = "history-item";
        node.innerHTML = `<strong>${escapeHtml(run.topic || "-")}</strong><div class="meta">${escapeHtml(run.started_at || "")}</div><div class="meta">${escapeHtml(run.summary || "")}</div>`;
        node.addEventListener("click", async () => {
          try {
            await getJson("/api/load-history-preview", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                markdown_path: run.markdown_path || "",
                topic: run.topic || ""
              })
            });
            refreshState();
          } catch (error) {
            alert(error.message || String(error));
          }
        });
        els.historyList.appendChild(node);
      });
    }

    function renderReferences(refs) {
      els.referenceSummary.textContent = refs.length ? `${refs.length}개 레퍼런스` : "레퍼런스 없음";
      els.referenceList.innerHTML = "";
      if (!refs.length) {
        els.referenceList.innerHTML = '<div class="meta">레퍼런스가 아직 없습니다.</div>';
        return;
      }
      refs.forEach((ref) => {
        const node = document.createElement("div");
        node.className = "ref-item";
        node.innerHTML = `<strong>${escapeHtml(ref.title || "-")}</strong><div class="meta">${escapeHtml(ref.source_type || "")} · ${escapeHtml(ref.publisher || "-")}</div><div class="meta">${escapeHtml(ref.url || "")}</div>`;
        els.referenceList.appendChild(node);
      });
    }

    function setReferenceCollapsed(collapsed) {
      els.referenceList.classList.toggle("open", !collapsed);
      els.referenceToggleBtn.classList.toggle("open", !collapsed);
      if (collapsed) {
        els.referenceSummary.textContent = els.referenceSummary.textContent || "접힘";
      }
    }

    function renderAgents(agents, statuses) {
      els.agentGrid.innerHTML = "";
      agents.forEach((agent) => {
        const status = statuses[agent.name] || "대기";
        const card = document.createElement("div");
        let cardClass = "agent-card";
        if (status === "작성 중") cardClass += " active";
        if (status === "완료") cardClass += " done";
        card.className = cardClass;
        card.innerHTML = `
          <div class="agent-head">
            <div class="agent-avatar">${avatarForAgent(agent.name)}</div>
            <div>
              <div class="agent-role">${escapeHtml(agent.name)}</div>
              <div class="agent-name">${escapeHtml(agent.role)}</div>
            </div>
          </div>
          <div class="agent-model">${escapeHtml(agent.provider)} / ${escapeHtml(agent.model)}</div>
          <div class="agent-state">${status === "작성 중" ? "발언 중" : escapeHtml(status)}</div>
        `;
        els.agentGrid.appendChild(card);
      });
    }

    function renderTableStatus(state) {
      const statuses = state.agent_statuses || {};
      const agents = state.agents || [];
      const speakingAgent = agents.find((agent) => statuses[agent.name] === "작성 중");
      const completedCount = Object.values(statuses).filter((status) => status === "완료").length;
      els.tableRound.textContent = state.current_round || "준비 중";
      if (speakingAgent) {
        els.tableStatus.textContent = `${speakingAgent.role}가 응답 중입니다`;
        els.tableNote.textContent = "스트리밍이 시작되면 에이전트 카드도 함께 강조됩니다.";
        els.tablePulse.className = "pulse";
      } else if (state.running) {
        els.tableStatus.textContent = "회의가 진행 중입니다";
        els.tableNote.textContent = `현재까지 ${completedCount}개 단계가 완료되었습니다.`;
        els.tablePulse.className = "pulse idle";
      } else if (completedCount > 0) {
        els.tableStatus.textContent = "회의가 완료되었습니다";
        els.tableNote.textContent = "결과 미리보기와 저장 버튼을 확인하세요.";
        els.tablePulse.className = "pulse idle";
      } else {
        els.tableStatus.textContent = "회의를 시작할 준비가 되었습니다";
        els.tableNote.textContent = "실행 버튼을 누르면 상태와 터미널 로그가 즉시 바뀌어야 합니다.";
        els.tablePulse.className = "pulse idle";
      }
    }

    function applyState(state) {
      syncFieldValue(els.projectName, state.project_name || "", "projectName");
      syncFieldValue(els.outputDir, state.output_dir || "", "outputDir");
      syncFieldValue(els.discussionRounds, state.discussion_rounds_input || "", "discussionRounds");
      syncFieldValue(els.criticRounds, state.critic_rounds_input || "", "criticRounds");
      syncFieldValue(els.topic, state.topic || "", "topic");
      syncFieldValue(els.brief, state.brief || "", "brief");
      syncFieldValue(els.openaiApiKey, state.openai_api_key || "", "openaiApiKey");
      syncFieldValue(els.anthropicApiKey, state.anthropic_api_key || "", "anthropicApiKey");
      els.heroProject.textContent = state.project_name || "default";
      els.statusText.textContent = state.status || "대기 중";
      els.roundText.textContent = state.current_round || "없음";
      els.heroOutput.textContent = state.output_dir || "";
      els.exportText.textContent = state.last_export || "없음";
      els.markdownPreview.innerHTML = markdownToHtml(state.markdown_preview || "");
      renderProjects(state.projects || [], state.project_name || "");
      renderHistory(state.project_runs || []);
      renderReferences(state.references || []);
      renderAgents(state.agents || [], state.agent_statuses || {});
      renderTableStatus(state);
      els.runBtn.disabled = !!state.running;
      els.stopBtn.disabled = !state.running;
      els.exportMdBtn.disabled = !state.can_export;
      els.exportJsonBtn.disabled = !state.can_export;
      els.settingsBtn.disabled = !!state.running;
    }

    async function refreshState() {
      try {
        const state = await getJson("/api/state");
        applyState(state);
      } catch (error) {
        console.error(error);
      }
    }

    async function saveSettings() {
      const data = await getJson("/api/save-settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          openai_api_key: els.openaiApiKey.value,
          anthropic_api_key: els.anthropicApiKey.value
        })
      });
      dirtyFields.delete("openaiApiKey");
      dirtyFields.delete("anthropicApiKey");
      setSettingsStatus(data.message || "저장되었습니다.", false);
      refreshState();
    }

    async function checkProviderHealth(providerType) {
      const button = providerType === "openai" ? els.checkOpenAIBtn : els.checkAnthropicBtn;
      const originalText = button.textContent;
      button.disabled = true;
      button.textContent = "테스트 중...";
      setProviderHealthStatus(providerType, `${providerType} 연결 테스트 중...`, false);
      try {
        const data = await getJson("/api/provider-health", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            provider_type: providerType,
            openai_api_key: els.openaiApiKey.value,
            anthropic_api_key: els.anthropicApiKey.value
          })
        });
        setProviderHealthStatus(providerType, data.message || "연결 성공", false);
        setSettingsStatus(data.message || "연결 성공", false);
      } catch (error) {
        const message = error.message || String(error);
        setProviderHealthStatus(providerType, message, true);
        setSettingsStatus(message, true);
      } finally {
        button.disabled = false;
        button.textContent = originalText;
      }
    }

    async function runMeeting() {
      els.statusText.textContent = "회의 시작 중";
      els.tableRound.textContent = "준비 중";
      els.tableStatus.textContent = "회의 시작 요청을 처리하고 있습니다";
      els.tableNote.textContent = "터미널에 즉시 시작 로그가 찍혀야 합니다.";
      els.runBtn.disabled = true;
      try {
        const data = await getJson("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            project_name: els.projectName.value,
            output_dir: els.outputDir.value,
            discussion_rounds: els.discussionRounds.value,
            critic_rounds: els.criticRounds.value,
            topic: els.topic.value,
            brief: els.brief.value,
            openai_api_key: els.openaiApiKey.value,
            anthropic_api_key: els.anthropicApiKey.value
          })
        });
        els.statusText.textContent = data.message || "회의 진행 중";
        dirtyFields.clear();
        refreshState();
      } catch (error) {
        els.runBtn.disabled = false;
        alert(error.message || String(error));
      }
    }

    async function stopMeeting() {
      try {
        await getJson("/api/stop", { method: "POST" });
      } catch (error) {
        alert(error.message || String(error));
      }
      refreshState();
    }

    function downloadResult(kind) {
      window.open(`/api/download?kind=${kind}`, "_blank");
      setTimeout(refreshState, 250);
    }

    bindDirtyField(els.projectName, "projectName");
    bindDirtyField(els.outputDir, "outputDir");
    bindDirtyField(els.discussionRounds, "discussionRounds");
    bindDirtyField(els.criticRounds, "criticRounds");
    bindDirtyField(els.topic, "topic");
    bindDirtyField(els.brief, "brief");
    bindDirtyField(els.openaiApiKey, "openaiApiKey");
    bindDirtyField(els.anthropicApiKey, "anthropicApiKey");

    els.settingsBtn.addEventListener("click", openSettings);
    els.cancelSettingsBtn.addEventListener("click", closeSettings);
    els.settingsModal.addEventListener("click", (event) => {
      if (event.target === els.settingsModal) closeSettings();
    });
    els.settingsForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        await saveSettings();
      } catch (error) {
        setSettingsStatus(error.message || String(error), true);
      }
    });
    els.checkOpenAIBtn.addEventListener("click", () => checkProviderHealth("openai"));
    els.checkAnthropicBtn.addEventListener("click", () => checkProviderHealth("anthropic"));
    els.referenceToggleBtn.addEventListener("click", () => {
      const isOpen = els.referenceList.classList.contains("open");
      setReferenceCollapsed(isOpen);
    });
    els.runForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      await runMeeting();
    });
    els.stopBtn.addEventListener("click", stopMeeting);
    els.exportMdBtn.addEventListener("click", () => downloadResult("md"));
    els.exportJsonBtn.addEventListener("click", () => downloadResult("json"));
    els.createProjectBtn.addEventListener("click", async () => {
      try {
        await getJson("/api/create-project", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ project_name: (els.projectName.value || "").trim() })
        });
        dirtyFields.clear();
        refreshState();
      } catch (error) {
        alert(error.message || String(error));
      }
    });

    setInterval(refreshState, 1200);
    setReferenceCollapsed(true);
    refreshState();
  </script>
</body>
</html>
"""


@dataclass
class ConversationEntry:
    agent_name: str
    role: str
    round_name: str
    content: str
    emoji: str


@dataclass
class GUIState:
    app_config: AppConfig
    project_name: str = "default"
    topic: str = ""
    brief: str = ""
    output_dir: str = ""
    discussion_rounds_input: str = ""
    critic_rounds_input: str = ""
    status: str = "대기 중"
    current_round: str = ""
    running: bool = False
    can_export: bool = False
    last_export: str = ""
    markdown_preview: str = ""
    engine: OrchestrationEngine | None = None
    worker_loop: asyncio.AbstractEventLoop | None = None
    worker_task: asyncio.Task[Any] | None = None
    agent_statuses: dict[str, str] = field(default_factory=dict)
    references: list[ReferenceSource] = field(default_factory=list)
    messages: list[ConversationEntry] = field(default_factory=list)


class PlanTeamGUI:
    def __init__(
        self,
        config_path: str | None = None,
        overrides: list[str] | None = None,
        topic: str | None = None,
        host: str = "127.0.0.1",
        port: int = 8765,
    ) -> None:
        self.config_path = config_path
        self.overrides = overrides or []
        self.host = host
        self.port = port
        self.logger = setup_logger()
        self.project_store = ProjectStore()
        self.app_config = load_config(self.config_path)
        if self.overrides:
            self.app_config = apply_overrides(self.app_config, self.overrides)
        default_project = "default"
        self.state = GUIState(
            app_config=self.app_config,
            project_name=default_project,
            topic=topic or "",
            output_dir=default_output_dir(),
            agent_statuses={
                name: "대기" for name, cfg in self.app_config.agents.items() if cfg.enabled
            },
        )
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._server: ThreadingHTTPServer | None = None

    def _estimate_rounds(self, topic: str, brief: str) -> tuple[int, int]:
        text = f"{topic}\n{brief}".strip().lower()
        score = 0
        if len(text) > 80:
            score += 1
        if len(text) > 220:
            score += 1
        if len([line for line in brief.splitlines() if line.strip()]) >= 4:
            score += 1

        complexity_terms = [
            "strategy", "roadmap", "architecture", "comparison", "tradeoff",
            "risk", "launch", "go-to-market", "pricing", "presentation",
            "migration", "security", "kubernetes", "multi", "plan",
            "전략", "로드맵", "아키텍처", "비교", "트레이드오프", "리스크",
            "출시", "발표", "마이그레이션", "보안", "시장", "사업", "실행계획",
        ]
        matched_terms = sum(1 for term in complexity_terms if term in text)
        if matched_terms >= 2:
            score += 1
        if matched_terms >= 5:
            score += 1

        discussion_rounds = min(5, max(1, 1 + score // 2))
        critic_rounds = min(5, max(1, 1 + (score - 1) // 3))
        return discussion_rounds, critic_rounds

    def _resolve_rounds(
        self,
        topic: str,
        brief: str,
        discussion_rounds_input: str,
        critic_rounds_input: str,
    ) -> tuple[int, int, str]:
        discussion_text = discussion_rounds_input.strip()
        critic_text = critic_rounds_input.strip()

        if not discussion_text and not critic_text:
            discussion_rounds, critic_rounds = self._estimate_rounds(topic, brief)
            return discussion_rounds, critic_rounds, "auto"

        try:
            discussion_rounds = int(discussion_text) if discussion_text else self.app_config.orchestrator.discussion_rounds
            critic_rounds = int(critic_text) if critic_text else self.app_config.orchestrator.critic_rounds
        except ValueError as exc:
            raise ValueError("라운드 입력은 1에서 5 사이 숫자여야 합니다.") from exc

        if not 1 <= discussion_rounds <= 5 or not 1 <= critic_rounds <= 5:
            raise ValueError("라운드는 1에서 5 사이만 입력할 수 있습니다.")
        return discussion_rounds, critic_rounds, "manual"

    def _build_runtime_config(
        self,
        output_dir: str,
        topic: str,
        brief: str,
        discussion_rounds_input: str = "",
        critic_rounds_input: str = "",
    ) -> AppConfig:
        config = load_config(self.config_path)
        if self.overrides:
            config = apply_overrides(config, self.overrides)
        config.orchestrator.output_dir = output_dir
        discussion_rounds, critic_rounds, _ = self._resolve_rounds(
            topic,
            brief,
            discussion_rounds_input,
            critic_rounds_input,
        )
        config.orchestrator.discussion_rounds = discussion_rounds
        config.orchestrator.critic_rounds = critic_rounds
        return config

    def _save_provider_settings(
        self,
        openai_api_key: str,
        anthropic_api_key: str,
    ) -> tuple[bool, str]:
        if self.state.running:
            return False, "실행 중에는 설정을 저장할 수 없습니다."

        try:
            save_provider_api_keys(openai_api_key, anthropic_api_key, self.config_path)
            config = load_config(self.config_path)
            if self.overrides:
                config = apply_overrides(config, self.overrides)
        except Exception as exc:
            return False, f"설정 저장 실패: {exc}"

        with self._lock:
            self.app_config = config
            self.state.app_config = config
        return True, "저장되었습니다."

    def _save_provider_settings_for_run(
        self,
        openai_api_key: str,
        anthropic_api_key: str,
    ) -> tuple[bool, str]:
        if not openai_api_key.strip() and not anthropic_api_key.strip():
            return True, ""
        return self._save_provider_settings(openai_api_key, anthropic_api_key)

    def _validate_runtime_config(self, config: AppConfig) -> str | None:
        required_providers = {
            cfg.provider
            for cfg in config.agents.values()
            if cfg.enabled
        }
        missing: list[str] = []

        for provider_type in required_providers:
            provider_cfg = config.providers.get(provider_type, ProviderConfig())
            if provider_type in {
                ProviderType.OPENAI,
                ProviderType.ANTHROPIC,
                ProviderType.GEMINI,
                ProviderType.OPENROUTER,
                ProviderType.VLLM,
            } and not provider_cfg.api_key.strip():
                missing.append(f"{provider_type.value} API key")
            if provider_type in {
                ProviderType.OLLAMA,
                ProviderType.LMSTUDIO,
                ProviderType.VLLM,
            } and not provider_cfg.base_url.strip():
                missing.append(f"{provider_type.value} base_url")

        if not missing:
            return None
        return "실행에 필요한 설정이 없습니다: " + ", ".join(sorted(set(missing)))

    def _format_runtime_error(self, exc: Exception) -> str:
        message = str(exc).strip() or exc.__class__.__name__
        lowered = message.lower()
        if "invalid_api_key" in lowered or "incorrect api key" in lowered:
            return "API 키가 잘못되었거나 만료되었습니다. 설정에서 키를 다시 저장하세요."
        if "authentication" in lowered and "401" in lowered:
            return "인증에 실패했습니다. provider API 키를 확인하세요."
        return message

    def _resolve_provider_model(self, provider_type: ProviderType) -> str:
        for cfg in self.app_config.agents.values():
            if cfg.enabled and cfg.provider == provider_type:
                return cfg.model
        defaults = {
            ProviderType.OPENAI: "gpt-4o",
            ProviderType.ANTHROPIC: "claude-3-5-sonnet-latest",
            ProviderType.GEMINI: "gemini-1.5-pro",
            ProviderType.OPENROUTER: "openai/gpt-4o",
            ProviderType.OLLAMA: "llama3.1",
            ProviderType.LMSTUDIO: "local-model",
            ProviderType.VLLM: "local-model",
        }
        return defaults.get(provider_type, "unknown-model")

    def _provider_config_for_health_check(
        self,
        provider_type: ProviderType,
        openai_api_key: str = "",
        anthropic_api_key: str = "",
    ) -> ProviderConfig:
        config = self.app_config.providers.get(provider_type, ProviderConfig()).model_copy(deep=True)
        if provider_type == ProviderType.OPENAI and openai_api_key.strip():
            config.api_key = openai_api_key.strip()
        if provider_type == ProviderType.ANTHROPIC and anthropic_api_key.strip():
            config.api_key = anthropic_api_key.strip()
        return config

    def _check_provider_health(
        self,
        provider_type: str,
        openai_api_key: str = "",
        anthropic_api_key: str = "",
    ) -> tuple[bool, str]:
        print(f"[GUI] 연결 테스트 요청: provider={provider_type}", flush=True)
        self.logger.warning("연결 테스트 요청: provider=%s", provider_type)
        try:
            normalized = ProviderType(provider_type)
        except ValueError:
            return False, f"지원하지 않는 provider입니다: {provider_type}"

        provider_config = self._provider_config_for_health_check(
            normalized,
            openai_api_key=openai_api_key,
            anthropic_api_key=anthropic_api_key,
        )
        if normalized in {ProviderType.OPENAI, ProviderType.ANTHROPIC} and not provider_config.api_key.strip():
            return False, f"{normalized.value} API key를 먼저 입력하세요."

        model = self._resolve_provider_model(normalized)

        async def runner() -> bool:
            client = create_client(normalized, provider_config, model)
            return await client.health_check()

        try:
            healthy = asyncio.run(runner())
        except Exception as exc:
            return False, self._format_runtime_error(exc)

        if healthy:
            return True, f"{normalized.value} 연결 확인 완료 ({model})"
        return False, f"{normalized.value} 연결 실패 ({model})"

    def _project_payload(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        projects = self.project_store.list_projects()
        project_rows = [
            {"name": p.name, "runs_count": len(p.runs), "updated_at": p.updated_at}
            for p in projects
        ]
        runs: list[dict[str, Any]] = []
        for p in projects:
            if p.name == self.state.project_name:
                runs = [r.model_dump() for r in p.runs[:8]]
                break
        return project_rows, runs

    def _serialize_state(self) -> dict[str, Any]:
        with self._lock:
            agents = []
            for name, cfg in self.app_config.agents.items():
                if not cfg.enabled:
                    continue
                meta = AGENT_META.get(name, {"emoji": "🤖", "role": name})
                agents.append({
                    "name": name,
                    "emoji": meta.get("emoji", "🤖"),
                    "role": meta.get("role", name),
                    "provider": cfg.provider.value,
                    "model": cfg.model,
                })
            projects, project_runs = self._project_payload()
            return {
                "project_name": self.state.project_name,
                "topic": self.state.topic,
                "brief": self.state.brief,
                "discussion_rounds_input": self.state.discussion_rounds_input,
                "critic_rounds_input": self.state.critic_rounds_input,
                "openai_api_key": self.app_config.providers.get(
                    ProviderType.OPENAI, ProviderConfig()
                ).api_key,
                "anthropic_api_key": self.app_config.providers.get(
                    ProviderType.ANTHROPIC, ProviderConfig()
                ).api_key,
                "output_dir": self.state.output_dir,
                "status": self.state.status,
                "current_round": self.state.current_round,
                "running": self.state.running,
                "can_export": self.state.can_export,
                "last_export": self.state.last_export,
                "markdown_preview": self.state.markdown_preview,
                "references": [r.model_dump() for r in self.state.references],
                "messages": [m.__dict__ for m in self.state.messages],
                "agents": agents,
                "agent_statuses": dict(self.state.agent_statuses),
                "projects": projects,
                "project_runs": project_runs,
            }

    def _select_project(self, project_name: str) -> None:
        project_name = project_name.strip() or "default"
        record = self.project_store.get_or_create(project_name)
        with self._lock:
            self.state.project_name = record.name
            if not self.state.output_dir.strip():
                self.state.output_dir = default_output_dir()

    def _create_project(self, project_name: str) -> tuple[bool, str]:
        name = project_name.strip() or "default"

        projects = self.project_store.list_projects()
        if any(project.name == name for project in projects):
            self._select_project(name)
            return True, name

        record = self.project_store.get_or_create(name)
        with self._lock:
            self.state.project_name = record.name
            if not self.state.output_dir.strip():
                self.state.output_dir = default_output_dir()
        return True, record.name

    def _start_run(
        self,
        project_name: str,
        topic: str,
        brief: str,
        output_dir: str,
        discussion_rounds_input: str = "",
        critic_rounds_input: str = "",
        openai_api_key: str = "",
        anthropic_api_key: str = "",
    ) -> tuple[bool, str]:
        ok, message = self._save_provider_settings_for_run(openai_api_key, anthropic_api_key)
        if not ok:
            return False, message
        try:
            discussion_rounds, critic_rounds, round_mode = self._resolve_rounds(
                topic,
                brief,
                discussion_rounds_input,
                critic_rounds_input,
            )
        except ValueError as exc:
            return False, str(exc)
        with self._lock:
            if self.state.running:
                return False, "이미 토론이 진행 중입니다."
            if not topic.strip():
                return False, "주제를 입력해주세요."
            self.state.project_name = project_name.strip() or "default"
            self.state.topic = topic.strip()
            self.state.brief = brief.strip()
            self.state.output_dir = output_dir.strip() or default_output_dir()
            self.state.discussion_rounds_input = discussion_rounds_input.strip()
            self.state.critic_rounds_input = critic_rounds_input.strip()
            self.state.status = f"회의 진행 중 (토론 {discussion_rounds}회 / 비평 {critic_rounds}회)"
            self.state.current_round = ""
            self.state.running = True
            self.state.can_export = False
            self.state.last_export = ""
            self.state.markdown_preview = ""
            self.state.references = []
            self.state.messages = []
            for name in list(self.state.agent_statuses):
                self.state.agent_statuses[name] = "대기"
        print(
            f"[GUI] 회의 시작: project={self.state.project_name} topic={self.state.topic} output={self.state.output_dir} discussion_rounds={discussion_rounds} critic_rounds={critic_rounds} mode={round_mode}",
            flush=True,
        )
        self.logger.warning(
            "회의 시작: project=%s topic=%s output=%s discussion_rounds=%s critic_rounds=%s mode=%s",
            self.state.project_name,
            self.state.topic,
            self.state.output_dir,
            discussion_rounds,
            critic_rounds,
            round_mode,
        )

        def runner() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self.state.worker_loop = loop

            async def on_message(agent_name: str, role: str, round_name: str, content: str, is_done: bool) -> None:
                with self._lock:
                    self.state.current_round = round_name
                    if not is_done:
                        self.state.agent_statuses[agent_name] = "작성 중"
                        return
                    self.state.agent_statuses[agent_name] = "완료"
                    if content:
                        meta = AGENT_META.get(agent_name, {"emoji": "🤖"})
                        self.state.messages.append(
                            ConversationEntry(
                                agent_name=agent_name,
                                role=role,
                                round_name=round_name,
                                content=content[:1400],
                                emoji=meta.get("emoji", "🤖"),
                            )
                        )

            async def main() -> None:
                try:
                    runtime_config = self._build_runtime_config(
                        self.state.output_dir,
                        self.state.topic,
                        self.state.brief,
                        self.state.discussion_rounds_input,
                        self.state.critic_rounds_input,
                    )
                    validation_error = self._validate_runtime_config(runtime_config)
                    if validation_error:
                        raise ValueError(validation_error)
                    with self._lock:
                        self.app_config = runtime_config
                    agents = create_all_agents(runtime_config)
                    engine = OrchestrationEngine(agents, runtime_config, on_message=on_message)
                    with self._lock:
                        self.state.engine = engine
                    self.state.worker_task = asyncio.current_task()
                    result = await engine.run(
                        self.state.topic,
                        planning_brief=self.state.brief,
                        project_name=self.state.project_name,
                    )
                    with self._lock:
                        self.state.references = result.references
                        self.state.status = "회의 완료"
                        self.state.running = False
                        self.state.can_export = True
                        self.state.markdown_preview = engine.get_full_markdown()
                except asyncio.CancelledError:
                    with self._lock:
                        self.state.status = "회의 중지"
                        self.state.running = False
                except Exception as exc:
                    formatted_error = self._format_runtime_error(exc)
                    if formatted_error == str(exc).strip():
                        self.logger.exception("GUI 실행 오류")
                    else:
                        self.logger.error("GUI 실행 오류: %s", formatted_error)
                    with self._lock:
                        self.state.status = f"오류: {formatted_error}"
                        self.state.running = False
                finally:
                    with self._lock:
                        self.state.worker_loop = None
                        self.state.worker_task = None

            try:
                loop.run_until_complete(main())
            finally:
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                loop.close()

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()
        return True, f"회의 시작됨 (토론 {discussion_rounds}회 / 비평 {critic_rounds}회)"

    def _stop_run(self) -> None:
        with self._lock:
            loop = self.state.worker_loop
            task = self.state.worker_task
        if loop and task:
            loop.call_soon_threadsafe(task.cancel)

    def _export(self, kind: str) -> tuple[bool, str]:
        with self._lock:
            engine = self.state.engine
            topic = self.state.topic
            output_dir = self.state.output_dir
            project_name = self.state.project_name
        if not engine:
            return False, "저장할 결과가 없습니다."
        md_path, json_path = save_outputs(topic, engine.get_full_markdown(), engine.get_json_result(), output_dir)
        self.project_store.register_run(
            project_name=project_name,
            topic=topic,
            markdown_path=md_path,
            json_path=json_path,
            summary=(engine.result.executive_summary or "")[:160],
        )
        saved_path = md_path if kind == "md" else json_path
        with self._lock:
            self.state.last_export = saved_path
        return True, saved_path

    def _build_download_payload(self, kind: str) -> tuple[bool, str, bytes, str, str]:
        with self._lock:
            engine = self.state.engine
            topic = self.state.topic
            project_name = self.state.project_name
        if not engine:
            return False, "저장할 결과가 없습니다.", b"", "", "application/octet-stream"

        ok, saved_path = self._export(kind)
        if not ok:
            return False, saved_path, b"", "", "application/octet-stream"

        safe_topic = sanitize_name(topic)
        if kind == "json":
            content = engine.get_json_result().encode("utf-8")
            filename = f"{safe_topic}.json"
            content_type = "application/json; charset=utf-8"
        else:
            content = engine.get_full_markdown().encode("utf-8")
            filename = f"{safe_topic}.md"
            content_type = "text/markdown; charset=utf-8"

        with self._lock:
            self.state.last_export = saved_path
            self.state.markdown_preview = engine.get_full_markdown()
        return True, filename, content, saved_path, content_type

    def _load_history_preview(self, markdown_path: str, topic: str = "") -> tuple[bool, str]:
        path_text = markdown_path.strip()
        if not path_text:
            return False, "불러올 Markdown 경로가 없습니다."

        path = Path(path_text).expanduser()
        if not path.exists() or not path.is_file():
            return False, f"파일을 찾을 수 없습니다: {path}"

        try:
            markdown = path.read_text(encoding="utf-8")
        except Exception as exc:
            return False, f"미리보기 불러오기 실패: {exc}"

        with self._lock:
            self.state.markdown_preview = markdown
            self.state.last_export = str(path)
            if topic.strip():
                self.state.topic = topic.strip()
        return True, str(path)

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:
        gui = self

        class Handler(BaseHTTPRequestHandler):
            def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
                encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def _send_bytes(self, body: bytes, filename: str, content_type: str) -> None:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}")
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    return json.loads(raw.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return {}

            def _read_form(self) -> dict[str, str]:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b""
                parsed = parse_qs(raw.decode("utf-8"))
                return {
                    key: values[0]
                    for key, values in parsed.items()
                    if values
                }

            def _send_empty(self, status: int = HTTPStatus.NO_CONTENT) -> None:
                self.send_response(status)
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.end_headers()

            def _send_html(self, body: str, status: int = HTTPStatus.OK) -> None:
                encoded = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path == "/":
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
                    self.send_header("Pragma", "no-cache")
                    body = HTML.encode("utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if parsed.path == "/api/state":
                    self._send_json(gui._serialize_state())
                    return
                if parsed.path == "/api/download":
                    kind = parse_qs(parsed.query).get("kind", ["md"])[0]
                    ok, filename, body, message, content_type = gui._build_download_payload(kind)
                    if not ok:
                        self._send_json({"ok": False, "message": filename}, status=HTTPStatus.BAD_REQUEST)
                        return
                    self._send_bytes(body, filename, content_type)
                    return
                self._send_json({"ok": False, "message": "not found"}, status=HTTPStatus.NOT_FOUND)

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path == "/start-discussion":
                    payload = self._read_form()
                    gui._start_run(
                        payload.get("project_name", ""),
                        payload.get("topic", ""),
                        payload.get("brief", ""),
                        payload.get("output_dir", ""),
                        payload.get("discussion_rounds", ""),
                        payload.get("critic_rounds", ""),
                        payload.get("openai_api_key", ""),
                        payload.get("anthropic_api_key", ""),
                    )
                    self._send_html("<!doctype html><html><body></body></html>")
                    return
                if parsed.path == "/save-settings":
                    payload = self._read_form()
                    ok, message = gui._save_provider_settings(
                        payload.get("openai_api_key", ""),
                        payload.get("anthropic_api_key", ""),
                    )
                    body = (
                        "<!doctype html><html><body><script>"
                        f"window.parent.__ptOnSettingsSaved && window.parent.__ptOnSettingsSaved({json.dumps(message, ensure_ascii=False)}, {json.dumps(ok)});"
                        "</script></body></html>"
                    )
                    self._send_html(body, status=HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
                    return
                payload = self._read_json()
                if parsed.path == "/api/run":
                    ok, message = gui._start_run(
                        payload.get("project_name", ""),
                        payload.get("topic", ""),
                        payload.get("brief", ""),
                        payload.get("output_dir", ""),
                        payload.get("discussion_rounds", ""),
                        payload.get("critic_rounds", ""),
                        payload.get("openai_api_key", ""),
                        payload.get("anthropic_api_key", ""),
                    )
                    self._send_json({"ok": ok, "message": message}, status=HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
                    return
                if parsed.path == "/api/stop":
                    gui._stop_run()
                    self._send_json({"ok": True})
                    return
                if parsed.path == "/api/save-settings":
                    ok, message = gui._save_provider_settings(
                        payload.get("openai_api_key", ""),
                        payload.get("anthropic_api_key", ""),
                    )
                    self._send_json({"ok": ok, "message": message}, status=HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
                    return
                if parsed.path == "/api/provider-health":
                    ok, message = gui._check_provider_health(
                        payload.get("provider_type", ""),
                        payload.get("openai_api_key", ""),
                        payload.get("anthropic_api_key", ""),
                    )
                    self._send_json({"ok": ok, "message": message}, status=HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
                    return
                if parsed.path == "/api/load-history-preview":
                    ok, message = gui._load_history_preview(
                        payload.get("markdown_path", ""),
                        payload.get("topic", ""),
                    )
                    self._send_json({"ok": ok, "message": message}, status=HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
                    return
                if parsed.path == "/api/export":
                    kind = parse_qs(parsed.query).get("kind", ["md"])[0]
                    ok, message = gui._export(kind)
                    self._send_json({"ok": ok, "message": message}, status=HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
                    return
                if parsed.path == "/api/select-project":
                    gui._select_project(payload.get("project_name", "default"))
                    self._send_json({"ok": True})
                    return
                if parsed.path == "/api/create-project":
                    ok, message = gui._create_project(payload.get("project_name", ""))
                    self._send_json({"ok": ok, "message": message}, status=HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
                    return
                self._send_json({"ok": False, "message": "not found"}, status=HTTPStatus.NOT_FOUND)

            def log_message(self, format: str, *args: Any) -> None:
                return

        return Handler

    def run(self, open_browser: bool = True) -> None:
        handler = self._make_handler()
        self._server = ThreadingHTTPServer((self.host, self.port), handler)
        url = f"http://{self.host}:{self.port}"
        print(f"Plan Team GUI running at {url}")
        if open_browser:
            threading.Timer(0.4, lambda: webbrowser.open(url)).start()
        try:
            self._server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self._server.server_close()


def run_gui(
    config_path: Optional[str] = None,
    overrides: Optional[list[str]] = None,
    topic: Optional[str] = None,
) -> None:
    gui = PlanTeamGUI(config_path=config_path, overrides=overrides, topic=topic)
    gui.run()
