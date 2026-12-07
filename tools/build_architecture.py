"""Offline scenes for the Korean architecture SVGs and editable Excalidraw files."""
import base64
import hashlib
import html
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 1600, 1300
TITLE = "Contoso 자산운용 투자 한도 컨트롤 타워 | Microsoft Fabric"
DESC = ("관리자가 준비한 Azure Database for PostgreSQL의 원천 테이블 10개를 파이프라인 Copy가 OneLake의 Lakehouse "
        "dbo 스키마로 적재하고, 이어서 Notebook이 검증한 뒤 gold 업무 데이터와 ops 운영 기록을 만듭니다. gold는 "
        "Ontology와 Graph, Data agent를 거쳐 M365 Copilot으로 이어지고, 위험 이벤트는 Eventhouse와 Operations agent를 "
        "거쳐 Teams로 전달됩니다. 담당자가 승인하면 Notebook이 체결을 기록하고 gold와 한도 점검을 다시 계산합니다. "
        "강사는 ops 운영 기록을 읽기 전용으로 보여 주는 Fabric app 대시보드를 시연합니다.")
APP_WIDTH, APP_HEIGHT = 1600, 1080
APP_TITLE = "엔터프라이즈 Fabric app 배포 구조 | Microsoft Fabric"
APP_DESC = ("플랫폼 팀이 조직 템플릿, 테넌트 설정, 단계별 작업 영역과 역할을 준비합니다. 개발자는 템플릿으로 앱을 "
            "만들어 rayfin CLI로 개발 작업 영역에 배포하고, 앱 소스와 앱 정의는 Git 저장소에서 검토합니다. 배포 "
            "파이프라인은 앱 정의만 테스트·운영 작업 영역으로 옮기므로 비밀 값은 단계마다 다시 입력하고 커넥터가 가리키는 "
            "작업 영역·항목 ID는 단계마다 확인합니다. "
            "운영 앱은 커넥터로 Fabric 데이터를 읽고 사용자에게 직접 공유하거나 org app으로 배포하며, OneLake 카탈로그와 "
            "App Metrics로 관리합니다. 서비스 주체로 CI에서 자동 배포하는 방법은 공식 문서끼리 설명이 달라 확인이 필요합니다.")

# Microsoft blue leads, neutrals carry the structure, green marks the approved path,
# dashed blue marks what the instructor demonstrates, dashed grey what the docs leave open.
BLUE, GREEN, GREY = "#0078D4", "#107C10", "#8A8886"
INK, SUBTLE, WHITE = "#1B1A19", "#605E5C", "#FFFFFF"
CARD_LINE, PANEL_LINE, SOFT_BLUE = "#D5DEE9", "#A9CBEB", "#9CC4EC"
FONT = "Segoe UI, Malgun Gothic, 맑은 고딕, Arial, sans-serif"
ROLES = {"flow": (BLUE, False), "approval": (GREEN, False), "demo": (BLUE, True),
         "use": (GREEN, False), "unverified": (GREY, True)}
PLAIN = ("#9FB1C8", WHITE, CARD_LINE, INK)
# Lakehouse schemas: raw copies, business data, operational records.
SCHEMAS = {
    "dbo": {"dark": "#4F5E75", "mid": "#8E9CB1", "light": "#E3E8EF", "tint": "#F6F8FA", "line": "#D2D9E3"},
    "gold": {"dark": "#855D00", "mid": "#DDA51D", "light": "#FAEBB4", "tint": "#FFFAEC", "line": "#EBD596"},
    "ops": {"dark": "#005A9E", "mid": "#2B88D8", "light": "#DEECF9", "tint": "#F3F8FD", "line": "#C7E0F4"},
}


def rounded(points, radius=14):
    """Orthogonal polyline as an SVG path with softened corners."""
    path = [f"M{points[0][0]:g},{points[0][1]:g}"]
    for (x0, y0), (x1, y1), (x2, y2) in zip(points, points[1:], points[2:]):
        a, b = math.hypot(x0 - x1, y0 - y1), math.hypot(x2 - x1, y2 - y1)
        r = min(radius, a / 2, b / 2)
        path.append(f"L{x1 + (x0 - x1) * r / a:g},{y1 + (y0 - y1) * r / a:g} "
                    f"Q{x1:g},{y1:g} {x1 + (x2 - x1) * r / b:g},{y1 + (y2 - y1) * r / b:g}")
    path.append(f"L{points[-1][0]:g},{points[-1][1]:g}")
    return " ".join(path)


class Diagram:
    def __init__(self, width=WIDTH, height=HEIGHT, title=TITLE, desc=DESC, *, stem="architecture", prefix="am"):
        self.width, self.height, self.title, self.desc = width, height, title, desc
        self.stem, self.prefix = stem, prefix
        self.elements, self.files, self.cards, self.routes = [], {}, [], []

    def element(self, kind, x, y, w, h, **extra):
        value = {
            "id": f"{self.prefix}-{len(self.elements)}", "type": kind, "x": x, "y": y,
            "width": w, "height": h, "angle": 0, "strokeColor": BLUE,
            "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 1.5,
            "strokeStyle": "solid", "roughness": 0, "opacity": 100, "groupIds": [],
            "frameId": None, "roundness": None, "seed": len(self.elements) + 1,
            "version": 1, "versionNonce": 1, "isDeleted": False,
            "boundElements": None, "updated": 0, "link": None, "locked": False,
        }
        value.update(extra)
        self.elements.append(value)
        return value

    # Shared styling hints live in customData: Excalidraw ignores them and falls
    # back to solid fills and black text, the SVG adds gradients, shadows and tints.
    def rect(self, x, y, w, h, *, fill=WHITE, line=CARD_LINE, width=1.25, dashed=False,
             radius=14, shadow=False, gradient=None):
        hints = {"radius": radius}
        if shadow:
            hints["shadow"] = True
        if gradient:
            hints["gradient"] = gradient
        self.element("rectangle", x, y, w, h, roundness={"type": 3} if radius else None,
                     backgroundColor=fill, strokeColor=line, strokeWidth=width,
                     strokeStyle="dashed" if dashed else "solid", customData=hints)

    def text(self, x, y, value, size=20, width=340, *, weight=400, fill=INK, align="left",
             split=False, spacing=0):
        # Measured-line layout is shared by both exports; no zero-sized text.
        hints = {"bold": weight >= 600, "weight": weight, "fill": fill}
        if split:
            hints["split"] = True
        if spacing:
            hints["spacing"] = spacing
        self.element("text", x, y, width, round(size * 1.4 * len(value.split("\n")), 2),
                     text=value, originalText=value, fontSize=size, fontFamily=2,
                     strokeColor="#000000", textAlign=align, verticalAlign="top",
                     containerId=None, autoResize=False, lineHeight=1.4, customData=hints)

    def icon(self, name, x, y, size=48):
        raw = (ROOT / "assets" / "icons" / f"{name}.svg").read_bytes()
        file_id = hashlib.sha256(raw).hexdigest()
        self.files[file_id] = {
            "id": file_id, "mimeType": "image/svg+xml", "created": 0,
            "dataURL": "data:image/svg+xml;base64," + base64.b64encode(raw).decode(),
            "lastRetrieved": 0,
        }
        # Respect the original aspect ratio, including the non-square Azure marks.
        tag = raw.decode().split(">")[0]
        viewbox = re.search(r'viewBox="([^"]+)"', tag)
        if viewbox:
            _, _, iw, ih = map(float, viewbox[1].split())
        else:
            iw = float(re.search(r'width="([0-9.]+)', tag)[1])
            ih = float(re.search(r'height="([0-9.]+)', tag)[1])
        w, h = size * iw / max(iw, ih), size * ih / max(iw, ih)
        self.element("image", x + (size-w)/2, y + (size-h)/2, w, h,
                     fileId=file_id, status="saved", scale=[1, 1], crop=None,
                     customData={"productIcon": name})

    def stroke(self, kind, points, *, color, width=2.25, dashed=False, start=False, end=False):
        x, y = points[0]
        self.element(kind, x, y,
                     max(p[0] for p in points)-min(p[0] for p in points),
                     max(p[1] for p in points)-min(p[1] for p in points),
                     points=[[px-x, py-y] for px, py in points],
                     startArrowhead="arrow" if start else None,
                     endArrowhead="arrow" if end else None,
                     startBinding=None, endBinding=None, strokeColor=color,
                     strokeWidth=width, strokeStyle="dashed" if dashed else "solid")

    def card(self, key, x, y, w, h, icon, title, detail, *, accent=None, dashed=False):
        self.cards.append({"id": key, "x": x, "y": y, "width": w, "height": h})
        self.rect(x, y, w, h, fill=accent[0] if accent else WHITE,
                  line=accent[1] if accent else CARD_LINE,
                  width=1.5 if accent else 1.25, dashed=dashed, shadow=not dashed)
        self.icon(icon, x+18, y+(h-54)/2, 54)
        top = y + (h - (36.8 + 28 * (detail.count("\n") + 1))) / 2
        self.text(x+86, top, title, 22, w-100, weight=600, split=True)
        self.text(x+86, top+36.8, detail, 20, w-100, fill=SUBTLE)

    def chip(self, key, x, y, w, h, title, detail, palette, *, plain=False, extra=None):
        accent, tint, line, ink = palette
        self.cards.append({"id": key, "x": x, "y": y, "width": w, "height": h, **(extra or {})})
        self.rect(x, y, w, h, fill=tint, line=line, width=1.25, radius=14)
        self.rect(x+12, y+14, 5, h-28, fill=accent, line="transparent", width=0, radius=3)
        if plain:
            self.text(x+28, y+16, title, 20, w-40, weight=600, fill=ink, split=True)
            self.text(x+28, y+44, detail, 20, w-40, fill=SUBTLE)
        else:
            self.text(x+28, y+16, title, 20, w-40, weight=700, fill=ink, spacing=1.2)
            self.text(x+28, y+44, detail, 20, w-40, weight=600)

    def schema(self, key, x, y, w, h, purpose):
        s = SCHEMAS[key]
        self.chip(key, x, y, w, h, key, purpose, (s["mid"], s["tint"], s["line"], s["dark"]),
                  extra={"role": "schema", "schema": key})

    def arrow(self, key, points, *, role="flow", both=False):
        color, dashed = ROLES[role]
        self.routes.append({"id": key, "points": points})
        self.stroke("arrow", points, color=color, dashed=dashed, start=both, end=True)

    def label(self, cx, cy, value, text_width, color):
        w = text_width + 32
        self.rect(cx-w/2, cy-15, w, 30, line=color, width=1.25, radius=15)
        self.text(cx-w/2, cy-14, value, 20, w, align="center")

    def header(self, subtitle, legend):
        self.rect(40, 28, 6, 74, fill=BLUE, line="transparent", width=0, radius=3,
                  gradient={"stops": ["#2AA9F5", "#0067B8"], "dir": "v"})
        self.text(62, 22, self.title, 34, 980, weight=700, split=True)
        self.text(62, 72, subtitle, 22, 980, fill=SUBTLE)
        lw = 20 + sum(82 + t for _, _, t in legend)
        self.rect(self.width - 40 - lw, 64, lw, 48, line=CARD_LINE, radius=24)
        x = self.width - 40 - lw + 24
        for role, name, text_width in legend:
            color, dashed = ROLES[role]
            self.stroke("arrow", [(x, 88), (x + 42, 88)], color=color, dashed=dashed, end=True)
            self.text(x + 54, 74, name, 20, text_width + 8)
            x += 54 + text_width + 28

    def boundary(self, y, h):
        self.rect(40, y, 1520, h, fill="#F2F7FD", line=PANEL_LINE, width=1.5, radius=24,
                  gradient={"stops": ["#F7FAFE", "#EBF3FC"], "dir": "v"})
        self.rect(60, y + 10, 250, 44, line="#CFE0F1", width=1, radius=22)
        self.icon("fabric", 70, y + 16, 32)
        self.text(114, y + 15.2, "Microsoft Fabric", 24, 190, weight=600)

    def svg(self):
        defs = [
            '<filter id="shadow" x="-6%" y="-6%" width="112%" height="125%" color-interpolation-filters="sRGB">'
            '<feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0B3A66" flood-opacity="0.12"/></filter>']
        body, gradients, markers = [], {}, {}

        def paint(color, hint):
            if not hint:
                return "none" if color == "transparent" else color
            key = json.dumps(hint, sort_keys=True)
            if key not in gradients:
                gradients[key] = f"grad{len(gradients)}"
                x2, y2 = {"h": (1, 0), "v": (0, 1), "d": (1, 1)}[hint["dir"]]
                stops = "".join(f'<stop offset="{i / (len(hint["stops"]) - 1):g}" stop-color="{c}"/>'
                                for i, c in enumerate(hint["stops"]))
                defs.append(f'<linearGradient id="{gradients[key]}" x1="0" y1="0" x2="{x2}" y2="{y2}">{stops}</linearGradient>')
            return f"url(#{gradients[key]})"

        def marker(color):
            name = "arrow-" + color.lstrip("#")
            if name not in markers:
                markers[name] = True
                defs.append(f'<marker id="{name}" markerUnits="userSpaceOnUse" markerWidth="14" markerHeight="12" '
                            f'refX="12.5" refY="6" orient="auto-start-reverse"><path d="M1,1 L12.5,6 L1,11 Z" '
                            f'fill="{color}" stroke="{color}" stroke-width="1.4" stroke-linejoin="round"/></marker>')
            return name

        for e in self.elements:
            x, y, w, h = (e[k] for k in ("x", "y", "width", "height"))
            kind, color, hints = e["type"], e["strokeColor"], e.get("customData") or {}
            dash = ' stroke-dasharray="6 7"' if e["strokeStyle"] == "dashed" else ""
            if kind == "rectangle":
                line = "none" if e["strokeWidth"] == 0 or color == "transparent" else color
                shadow = ' filter="url(#shadow)"' if hints.get("shadow") else ""
                body.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{hints.get("radius", 0)}" '
                            f'fill="{paint(e["backgroundColor"], hints.get("gradient"))}" stroke="{line}" '
                            f'stroke-width="{e["strokeWidth"]}"{dash}{shadow}/>')
            elif kind == "text":
                size, centered = e["fontSize"], e["textAlign"] == "center"
                weight = hints.get("weight", 600 if hints.get("bold") else 400)
                anchor = ' text-anchor="middle"' if centered else ""
                anchor += f' letter-spacing="{hints["spacing"]}"' if hints.get("spacing") else ""
                for i, line in enumerate(e["text"].split("\n")):
                    head, sep, tail = line.partition(" | ") if hints.get("split") else (line, "", "")
                    rest = (f'<tspan font-weight="400" fill="{SUBTLE}"> | {html.escape(tail)}</tspan>' if sep else "")
                    body.append(f'<text x="{x + w / 2 if centered else x:g}" y="{y + size * 1.1 + i * size * 1.4:g}"{anchor} '
                                f'font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
                                f'fill="{hints.get("fill", "#000000")}">{html.escape(head)}{rest}</text>')
            elif kind == "image":
                url = self.files[e["fileId"]]["dataURL"]
                body.append(f'<image x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" href="{url}" preserveAspectRatio="xMidYMid meet"/>')
            elif kind in ("arrow", "line"):
                points = [(x + px, y + py) for px, py in e["points"]]
                heads = "".join(f' marker-{side}="url(#{marker(color)})"' for side, key in
                                (("end", "endArrowhead"), ("start", "startArrowhead")) if e[key])
                body.append(f'<path d="{rounded(points)}" fill="none" stroke="{color}" stroke-width="{e["strokeWidth"]}" '
                            f'stroke-linecap="round" stroke-linejoin="round"{heads}{dash}/>')
        return "\n".join([
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{html.escape(self.title)}</title>',
            f'<desc id="desc">{html.escape(self.desc)}</desc>',
            f'<rect width="{self.width}" height="{self.height}" fill="white"/>',
            "<defs>", *defs, "</defs>", *body, "</svg>"]) + "\n"

    def save(self):
        folder = ROOT / "assets"
        scene = {"width": self.width, "height": self.height, "cards": self.cards,
                 "routes": self.routes, "elements": self.elements, "files": self.files}
        (folder / f"{self.stem}.scene.json").write_text(
            json.dumps(scene, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (folder / f"{self.stem}.excalidraw").write_text(json.dumps({
            "type": "excalidraw", "version": 2, "source": "fabric-finance-workshop",
            "elements": self.elements, "files": self.files,
            "appState": {"viewBackgroundColor": "#ffffff"},
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (folder / f"{self.stem}.svg").write_text(self.svg(), encoding="utf-8")


def build():
    d = Diagram()
    d.header("시스템마다 다른 코드를 연결해 한도 위험을 찾고, 담당자가 승인한 리밸런싱안을 반영합니다.",
             (("flow", "실습 흐름", 85), ("approval", "승인 후 반영", 110), ("demo", "강사 시연", 85)))

    # Card columns shared by the rows below OneLake; the ops chip sits over the last one.
    col = [80, 451, 822, 1194]
    cw = 326
    mid = [c + cw / 2 for c in col]

    # The source database sits above the Fabric boundary, centred over the pipeline it feeds.
    chip_w, chip_gap, chip_x0 = 206, 41, 266
    chips = [chip_x0 + i * (chip_w + chip_gap) for i in range(5)]
    pipe_mid = chips[0] + chip_w / 2
    d.card("postgres", 80, 132, 2 * (pipe_mid - 80), 104, "postgresql", "Azure Database for PostgreSQL",
           "원천 테이블 10개 · 참가자별 읽기 전용 로그인")

    d.boundary(260, 830)

    # The demo dashboard only reads ops, so it sits straight above that chip.
    d.card("app", col[3], 282, cw, 96, "fabric-app", "Fabric app | 대시보드", "ops 읽기 전용 · 시연",
           accent=(WHITE, SOFT_BLUE), dashed=True)

    # One schema-enabled Lakehouse in OneLake: raw copies, business data, operational records.
    d.rect(80, 414, 1440, 280, fill="#E6F0FB", line="#B5D1EE", width=1.25, radius=22,
           gradient={"stops": ["#EDF5FD", "#D8E8F8"], "dir": "v"})
    d.rect(96, 428, 1408, 184, line="#C5D6EA", width=1.25, radius=16, shadow=True)
    d.icon("lakehouse", 145, 461.6, 52)
    d.text(96, 519.6, "Lakehouse", 22, 150, weight=600, align="center")
    d.text(96, 550.4, "lh_am", 20, 150, fill=SUBTLE, align="center")
    d.stroke("line", [(246, 452), (246, 588)], color="#E3EAF3", width=1.5)
    d.chip("pipeline", chips[0], 476, chip_w, 88, "Pipeline | Copy", "pl_am_ingest", PLAIN, plain=True)
    d.schema("dbo", chips[1], 476, chip_w, 88, "원천 복사본 10개")
    d.chip("notebook", chips[2], 476, chip_w, 88, "Notebook | 검증", "Gold·한도 점검", PLAIN, plain=True)
    d.schema("gold", chips[3], 476, chip_w, 88, "업무 데이터 7개")
    d.schema("ops", chips[4], 476, chip_w, 88, "검증·판정 기록")
    d.rect(110, 629, 46, 46, line="#CFE0F1", width=1, radius=12)
    d.icon("onelake", 116, 635, 34)
    d.text(170, 635.2, "OneLake | 공통 저장소", 24, 330, weight=600, split=True)

    d.card("ontology", col[0], 754, cw, 120, "ontology", "Ontology", "엔터티·관계·규칙")
    d.card("graph", col[1], 754, cw, 120, "graph", "Graph", "실질 차주 노출 · GQL")
    d.card("eventhouse", col[3], 754, cw, 120, "eventhouse", "Eventhouse", "위험 이벤트 상태")
    d.card("dataagent", col[0], 928, cw, 132, "data-agent", "Data agent", "업무 질문·근거 답변")
    d.card("apply", col[2], 928, cw, 132, "notebook", "Notebook | 승인 반영",
           "체결 기록 → 재계산\n실제 주문·원천 변경 없음")
    d.card("operations", col[3], 928, cw, 132, "operations-agent", "Operations agent", "한도 위험 감시·제안")

    # Consumers and approvers sit below the Fabric boundary.
    d.card("m365", col[0], 1140, cw, 120, "copilot", "M365 Copilot", "게시한 에이전트에 질문")
    d.card("teams", col[3], 1140, cw, 120, "teams", "Teams", "제안 확인·승인",
           accent=("#F4FAF4", "#8CC08C"))

    d.arrow("postgres-to-pipeline", [(pipe_mid, 236), (pipe_mid, 476)])
    for (a, b), key in zip(zip(chips, chips[1:]), ("pipeline-to-dbo", "dbo-to-notebook",
                                                    "notebook-to-gold", "gold-to-ops")):
        d.arrow(key, [(a + chip_w, 520), (b, 520)])
    gold_mid, ops_mid = chips[3] + chip_w / 2, chips[4] + chip_w / 2
    d.arrow("ops-to-app", [(ops_mid, 476), (ops_mid, 378)], role="demo")
    d.arrow("gold-to-ontology", [(gold_mid, 564), (gold_mid, 724), (mid[0], 724), (mid[0], 754)])
    d.arrow("ops-to-eventhouse", [(ops_mid, 564), (mid[3], 754)])
    d.arrow("ontology-to-graph", [(col[0] + cw, 814), (col[1], 814)])
    d.arrow("ontology-to-dataagent", [(mid[0], 874), (mid[0], 928)])
    d.arrow("eventhouse-to-operations", [(mid[3], 874), (mid[3], 928)])
    d.arrow("dataagent-to-m365", [(mid[0], 1060), (mid[0], 1140)])
    d.arrow("operations-to-teams", [(mid[3], 1060), (mid[3], 1140)])
    d.arrow("teams-to-apply", [(col[3], 1200), (mid[2], 1200), (mid[2], 1060)], role="approval")
    gap = (col[2] + cw + col[3]) / 2
    d.arrow("apply-to-lakehouse", [(col[2] + cw, 994), (gap, 994), (gap, 612)], role="approval")
    d.label(mid[3], 724, "위험 이벤트 전송", 150, SOFT_BLUE)
    d.label(gap, 901, "체결 기록 → 재계산", 175, GREEN)
    d.label(mid[0], 1115, "Agent Store 게시", 150, SOFT_BLUE)
    d.label((col[3] + mid[2]) / 2, 1200, "Teams 승인", 100, GREEN)
    d.save()
    print(f"Built Korean architecture SVG + Excalidraw + shared scene ({WIDTH}×{HEIGHT}).")


def build_app_deploy():
    """How an enterprise lets teams ship Fabric apps: templates, staged workspaces, Git, sharing and controls."""
    d = Diagram(APP_WIDTH, APP_HEIGHT, APP_TITLE, APP_DESC, stem="fabric-app-deploy", prefix="deploy")
    d.header("조직 템플릿으로 시작해 개발 작업 영역에 배포하고, 배포 파이프라인으로 운영에 올립니다.",
             (("flow", "배포 흐름", 85), ("use", "앱 사용", 65), ("unverified", "확인 필요", 85)))
    col = [80, 451, 822, 1194]
    cw = 326
    mid = [c + cw / 2 for c in col]

    # Outside Fabric: the platform team's template, the developer, the Git repository and the app's users.
    ty, th = 136, 124
    d.card("template", col[0], ty, cw, th, "fabric-app", "템플릿 | 플랫폼 팀", "rayfin-template.yml\nGit 태그로 버전 고정")
    d.card("developer", col[1], ty, cw, th, "users", "개발자 | rayfin CLI", "rayfin init -t 템플릿\nrayfin login → up")
    d.card("git", col[2], ty, cw, th, "branch", "Git 저장소", "앱 소스 · 앱 정의\nPull request 검토 · CI")
    d.card("users", col[3], ty, cw, th, "groups", "앱 사용자", "직접 공유 · org app\nRun and interact 권한")

    fy, fh = 300, 580
    d.boundary(fy, fh)

    # One workspace per stage; the deployment pipeline promotes the app definition between them.
    by, bh = 392, 200
    d.rect(431, by, 1109, bh, fill="#E6F0FB", line="#B5D1EE", width=1.25, radius=22,
           gradient={"stops": ["#EDF5FD", "#D8E8F8"], "dir": "v"})
    sy, sh = by + 20, 124
    d.card("dev", col[1], sy, cw, sh, "fabric-app", "개발 작업 영역", "개발자 Contributor\n직접 배포 · Git 연동")
    d.card("test", col[2], sy, cw, sh, "fabric-app", "테스트 작업 영역", "검증 · 사용자 테스트\n테스트 데이터 연결")
    d.card("prod", col[3], sy, cw, sh, "fabric-app", "운영 작업 영역", "배포 담당만 변경\n사용자에게 공유")
    d.text(col[1], sy + sh + 14, "배포 파이프라인 | 앱 정의만 옮기고 데이터 행·비밀 값은 옮기지 않습니다",
           20, 720, weight=600, split=True)

    # The platform team's controls live in Fabric itself.
    gy, gh = by, 456
    d.cards.append({"id": "controls", "x": col[0], "y": gy, "width": cw, "height": gh})
    d.rect(col[0], gy, cw, gh, line="#C5D6EA", width=1.25, radius=16, shadow=True)
    d.text(col[0] + 20, gy + 16, "통제·관찰 | 플랫폼 팀", 22, cw - 40, weight=600, split=True)
    controls = (("fabric", "테넌트 설정", "앱 항목: 개발자 그룹만\n익명 데이터 접근: 끔"),
                ("workspace", "작업 영역 역할", "개발: 개발자 Contributor\n운영: 배포 담당만"),
                ("onelake", "OneLake 카탈로그", "Govern → Apps\n앱 목록 · 차단(Block)"),
                ("fabric-app", "App Metrics", "Manage app → Metrics\n로그인 · 쿼리 · 오류"))
    for i, (icon, title, detail) in enumerate(controls):
        ry = gy + 64 + i * 96
        if i:
            d.stroke("line", [(col[0] + 20, ry - 10), (col[0] + cw - 20, ry - 10)], color="#E3EAF3", width=1.5)
        d.icon(icon, col[0] + 18, ry + 4, 40)
        d.text(col[0] + 74, ry, title, 20, cw - 90, weight=600)
        d.text(col[0] + 74, ry + 28, detail, 20, cw - 90, fill=SUBTLE)

    # What the pipeline does not carry, and the data the production app reads.
    ly = by + bh + 40
    d.chip("stage-settings", col[1], ly, cw, 144, "단계마다 설정 | 테스트·운영",
           "비밀 값 (이름만 옮겨짐)\n커넥터 작업 영역·항목 ID\n리디렉션 URI · 공유 대상", PLAIN, plain=True)
    d.card("data", col[2], ly, cw, 124, "lakehouse", "Fabric 데이터", "Lakehouse · Warehouse\n앱 권한 또는 사용자 권한")

    # Outside Fabric: what to check before adopting, and optional telemetry.
    ny, nh = fy + fh + 40, 120
    d.chip("caveats", col[0], ny, col[2] + cw - col[0], nh, "도입 전 확인 | 공식 문서 기준",
           "테넌트·작업 영역 Private Link와 작업 영역 아웃바운드 액세스 보호를 아직 지원하지 않습니다.\n"
           "서비스 주체로 CI에서 자동 배포하는 방법은 공식 문서끼리 설명이 달라 직접 확인해야 합니다.",
           ("#DDA51D", "#FFFAEC", "#EBD596", "#855D00"), plain=True)
    d.card("insights", col[3], ny, cw, nh, "application-insights", "Application Insights",
           "선택 · rayfin telemetry\n앱 이벤트·로그")

    tm, lane, sm, dm = ty + th / 2, fy + 46, sy + sh / 2, ly + 62
    d.arrow("template-to-developer", [(col[0] + cw, tm), (col[1], tm)])
    d.arrow("developer-to-git", [(col[1] + cw, tm), (col[2], tm)])
    d.arrow("developer-to-dev", [(mid[1] - 54, ty + th), (mid[1] - 54, sy)])
    d.arrow("git-sync-dev", [(col[2] + 58, ty + th), (col[2] + 58, lane), (mid[1] + 86, lane),
                             (mid[1] + 86, sy)], both=True)
    d.arrow("ci-to-test", [(col[2] + 268, ty + th), (col[2] + 268, sy)], role="unverified")
    d.arrow("prod-to-users", [(mid[3], sy), (mid[3], ty + th)], role="use")
    d.arrow("dev-to-test", [(col[1] + cw, sm), (col[2], sm)])
    d.arrow("test-to-prod", [(col[2] + cw, sm), (col[3], sm)])
    d.arrow("data-to-prod", [(col[2] + cw, dm), (col[3] + 40, dm), (col[3] + 40, sy + sh)], role="use")
    d.arrow("prod-to-insights", [(mid[3], sy + sh), (mid[3], ny)], role="use")
    d.label(mid[1] - 54, lane, "rayfin up", 76, SOFT_BLUE)
    d.label((col[2] + 58 + mid[1] + 86) / 2, lane, "Git 연동", 70, SOFT_BLUE)
    d.label(col[2] + 268, lane, "CI 자동 배포 · 확인 필요", 205, "#C8C6C4")
    d.label(mid[3], lane, "공유", 40, GREEN)
    d.label(col[3] + 40, by + bh + 22, "커넥터", 60, GREEN)
    d.label(mid[3], ly + 150, "앱 이벤트·로그 (선택)", 190, GREEN)
    d.save()
    print(f"Built Fabric app deployment SVG + Excalidraw + shared scene ({APP_WIDTH}×{APP_HEIGHT}).")


if __name__ == "__main__":
    build()
    build_app_deploy()
