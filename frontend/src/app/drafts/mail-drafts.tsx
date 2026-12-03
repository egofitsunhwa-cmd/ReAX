"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { button } from "@/components/ds";
import { select } from "@/components/chip";
import { KIND_LABEL, buildRows, isIssueKind, summary } from "@/lib/b/drafts";
import { requestAgain } from "../approvals/actions";
import type { ContactHistory, Draft, DraftKind, DraftPreview, InterestRecord } from "@/lib/b/types";

import {
  approveDraft,
  fetchContactHistory,
  fetchInterest,
  fetchPreview,
  generateDrafts,
  regenerateDraft,
} from "./actions";
import { AnswerPanel } from "./answer-panel";
import type { DraftsData } from "./data";
import { DraftEditor } from "./draft-editor";
import { DraftList, isAttention, type Filter } from "./draft-list";
import { PreviewModal } from "./preview-modal";
import { BatchOps } from "./batch-ops";
import { MailPolicy } from "./mail-policy";
import { HistoryCard, JudgementCard, PolicyCheckCard } from "./side-panels";
import { ThankYouOps } from "./thank-you-ops";

const TABS: { kind: DraftKind; label: string }[] = (
  ["thank_you", "custom", "answer", "regular", "newsletter"] as DraftKind[]
).map((kind) => ({ kind, label: KIND_LABEL[kind] }));
const PERSONAL: DraftKind[] = ["thank_you", "custom", "answer"];

const issueOf = (list: Draft[]) =>
  [...new Set(list.map((d) => d.issue_date).filter((x): x is string => !!x))].sort().reverse()[0] ?? "";

export function MailDrafts({
  data,
  canEdit,
  isHead,
  focus,
}: {
  data: DraftsData;
  canEdit: boolean;
  isHead: boolean;
  /** 검색 결과에서 넘어온 경우: 열 탭·초안·회차 */
  focus?: { tab?: string; draftId?: string; issue?: string };
}) {
  const router = useRouter();
  const [tab, setTab] = useState<DraftKind>(TABS.find((t) => t.kind === focus?.tab)?.kind ?? "thank_you");
  const [issue, setIssue] = useState(focus?.issue ?? "");
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedKey, setSelectedKey] = useState<string | null>(focus?.draftId ? `d${focus.draftId}` : null);
  // 비동기로 받은 값은 어떤 초안의 것인지 키와 함께 저장하고, 현재 선택과 맞을 때만 쓴다 (effect 안에서 초기화하지 않기 위해)
  const [previewBox, setPreviewBox] = useState<{ key: string; data: DraftPreview } | null>(null);
  const [showPreview, setShowPreview] = useState(false);
  const [historyBox, setHistoryBox] = useState<{ key: string; data: ContactHistory } | null>(null);
  const [interestBox, setInterestBox] = useState<{ key: string; data: InterestRecord } | null>(null);
  const [checked, setChecked] = useState<Set<number>>(new Set());
  const [toast, setToast] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 6000);
    return () => clearTimeout(t);
  }, [toast]);

  const bulk = data[tab === "newsletter" ? "newsletter" : "regular"];
  const issues = useMemo(
    () => [...new Set(bulk.map((d) => d.issue_date).filter((x): x is string => !!x))].sort().reverse(),
    [bulk],
  );
  const currentIssue = issue && issues.includes(issue) ? issue : (issues[0] ?? "");
  const byKind: Record<"thank_you" | "custom" | "answer", Draft[]> = {
    thank_you: data.thankYou,
    custom: data.custom,
    answer: data.answer,
  };
  const drafts: Draft[] = isIssueKind(tab)
    ? bulk.filter((d) => d.issue_date === currentIssue)
    : byKind[tab as "thank_you" | "custom" | "answer"];
  const attended = useMemo(() => (data.attended.length ? new Set(data.attended) : undefined), [data.attended]);
  const rows = useMemo(
    () => buildRows({ kind: tab, drafts, people: data.people, attended }),
    [tab, drafts, data.people, attended],
  );
  const sum = summary(
    rows,
    tab === "thank_you" || tab === "custom" ? (data.event?.applications ?? rows.length) : rows.length,
  );
  const live = (list: Draft[]) => list.filter((d) => d.status !== "excluded").length;
  const counts: Record<DraftKind, number> = {
    thank_you: live(data.thankYou),
    custom: live(data.custom),
    answer: live(data.answer),
    regular: live(data.regular.filter((d) => d.issue_date === (tab === "regular" ? currentIssue : issueOf(data.regular)))),
    newsletter: live(data.newsletter.filter((d) => d.issue_date === (tab === "newsletter" ? currentIssue : issueOf(data.newsletter)))),
  };

  const row = rows.find((r) => r.key === selectedKey) ?? rows[0] ?? null;
  const draft = row?.draft ?? null;
  const attention = rows.filter((r) => isAttention(r.kind)).length;
  const monitor = data.monitor.find((m) => m.event_id === data.eventId);
  const approvedCount = data.thankYou.filter((d) => d.approved_at).length;
  const batchApproved = drafts.filter((d) => d.approved_at && d.status !== "excluded").length;
  const batchStamp = drafts.map((d) => `${d.id}.${d.version}.${d.approved_at ? 1 : 0}.${d.sent_at ? 1 : 0}.${d.status}`).join(",");

  // 선택한 초안의 미리보기(발신자·받는 사람)와, 맞춤·감사 메일의 관심사 판단 근거를 읽는다
  const previewKey = draft ? `${draft.id}:${draft.version}` : "";
  const interestKey =
    draft?.participant_id && draft.event_id && PERSONAL.includes(tab) ? `${draft.participant_id}:${draft.event_id}` : "";
  const preview = previewBox && previewBox.key === previewKey ? previewBox.data : null;
  const interest = interestBox && interestBox.key === interestKey ? interestBox.data : null;
  const historyKey = draft?.participant_id && tab !== "thank_you" ? `${draft.participant_id}:${draft.version}:${draft.sent_at ? 1 : 0}` : "";
  const history = historyBox && historyBox.key === historyKey ? historyBox.data : null;

  useEffect(() => {
    if (!draft) return;
    let alive = true;
    void fetchPreview(draft.id).then((r) => {
      if (alive && r.ok) setPreviewBox({ key: previewKey, data: r.data });
    });
    return () => {
      alive = false;
    };
  }, [draft, previewKey]);
  useEffect(() => {
    if (!interestKey || !draft?.participant_id || !draft.event_id) return;
    let alive = true;
    void fetchInterest(draft.participant_id, draft.event_id).then((r) => {
      if (alive && r.ok) setInterestBox({ key: interestKey, data: r.data });
    });
    return () => {
      alive = false;
    };
  }, [draft, interestKey]);

  useEffect(() => {
    if (!historyKey || !draft?.participant_id) return;
    let alive = true;
    void fetchContactHistory(draft.participant_id).then((r) => {
      if (alive && r.ok) setHistoryBox({ key: historyKey, data: r.data });
    });
    return () => {
      alive = false;
    };
  }, [draft, historyKey]);

  async function act(fn: () => Promise<{ ok: true; msg: string } | { ok: false; message: string }>) {
    setBusy(true);
    const r = await fn();
    setBusy(false);
    setToast(r.ok ? r.msg : r.message);
    if (r.ok) router.refresh();
  }
  const regenerate = () => {
    if (!draft || !window.confirm("새 초안으로 바꿉니다. 지금 내용은 수정 이력에 남고, 승인은 다시 받아야 합니다. 계속할까요?")) return;
    void act(async () => {
      const r = await regenerateDraft(draft.id);
      return r.ok ? { ok: true as const, msg: "초안을 다시 만들었습니다. 승인은 다시 받아야 합니다." } : r;
    });
  };
  const approve = () =>
    draft &&
    void act(async () => {
      const r = await approveDraft(draft.id);
      return r.ok ? { ok: true as const, msg: "승인했습니다." } : r;
    });
  // 운영 매니저: 본부장 승인 큐에 올린다 (한 통씩 확인할 메일은 큐에서 개별 승인으로 표시됨)
  const requestApproval = () =>
    draft &&
    void act(async () => {
      const r = await requestAgain(draft.id);
      if (!r.ok) return r;
      return { ok: true as const, msg: r.data.results[0]?.message ?? "승인 요청했습니다." };
    });
  const generate = () =>
    void act(async () => {
      const r = await generateDrafts(
        isIssueKind(tab)
          ? { kind: tab, issueDate: currentIssue }
          : { kind: tab === "answer" ? "custom" : tab, eventId: data.eventId },   // 답변 메일은 맞춤 연락 생성에서 함께 만들어진다
      );
      return r.ok
        ? { ok: true as const, msg: `초안을 생성했습니다 · ${Object.entries(r.data).map(([k, v]) => `${k} ${v}`).join(" · ")}` }
        : r;
    });

  // 영업팀에 넘어가 보류된 메일은 여기서 승인하지 않고 승인 큐로 보낸다 (본부장이 '영업 중이지만 보내기')
  const onHold = !!draft?.sales_hold && draft.status === "ready" && !draft.sent_at;
  const ready = !!draft && !onHold && draft.status === "ready" && !draft.approved_at && !draft.sent_at;
  const canApprove = isHead && ready;
  const canRequest = canEdit && (onHold || (!isHead && ready));

  return (
    <>
      <div className="flex items-end justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">메일 초안</h1>
          <p className="text-xs text-ds-muted">
            AI 초안 생성 후 내부에서 이름·이메일을 결합합니다 · 정책 검사 통과 후 승인 요청
          </p>
        </div>
        <div className="flex items-center gap-3">
          {isIssueKind(tab) ? (
            <select className={select} aria-label="회차 선택" value={currentIssue} onChange={(e) => setIssue(e.target.value)}>
              {issues.map((i) => (
                <option key={i} value={i}>{i} 회차</option>
              ))}
            </select>
          ) : (
            <select
              className={select}
              aria-label="행사 선택"
              value={data.eventId}
              onChange={(e) => router.push(`/drafts?event=${e.target.value}`)}
            >
              {data.monitor.map((m) => (
                <option key={m.event_id} value={m.event_id}>{m.event_id} · {m.name}</option>
              ))}
            </select>
          )}
          <button
            type="button"
            className={button.text}
            disabled={!canEdit || !draft || !!draft.sent_at || busy}
            onClick={regenerate}
          >
            재생성
          </button>
          <button type="button" className={button.secondary} disabled={!preview} onClick={() => setShowPreview(true)}>
            미리보기
          </button>
          <button
            type="button"
            className={button.primary}
            disabled={!(onHold || !isHead ? canRequest : canApprove) || busy}
            onClick={onHold || !isHead ? requestApproval : approve}
            title={onHold ? "영업팀에 넘어간 고객입니다. 승인 현황에서 본부장이 '영업 중이지만 보내기'로 승인합니다" : isHead ? undefined : "본부장 승인 현황에 올립니다. 승인은 본부장이 합니다"}
          >
            {onHold ? "승인 현황으로 보내기" : isHead ? "승인" : "승인 요청"}
          </button>
        </div>
      </div>

      <div role="tablist" className="flex items-center gap-1 border-b border-ds-line">
        {TABS.map((t) => {
          const on = tab === t.kind;
          return (
            <button
              key={t.kind}
              role="tab"
              type="button"
              aria-selected={on}
              onClick={() => {
                setTab(t.kind);
                setSelectedKey(null);
                setFilter("all");
                setChecked(new Set());
              }}
              className={`-mb-px border-b-2 px-3 pt-2 pb-2.5 text-sm ${on ? "border-ds-brand-500 font-medium text-ds-strong" : "border-transparent text-ds-muted"}`}
            >
              {t.label} <span className={on ? "text-ds-text" : "text-ds-muted"}>{counts[t.kind]}</span>
            </button>
          );
        })}
        {attention > 0 && (
          <button
            type="button"
            onClick={() => setFilter("attention")}
            className="ml-auto mb-1 rounded-lg border border-ds-line px-2.5 py-[7px] text-xs font-medium"
            title="담당자 확인이 필요한 항목만 보기"
          >
            담당자 확인 <span className="rounded-full bg-ds-danger-500 px-1.5 py-px text-[11px] text-white">{attention}</span>
          </button>
        )}
      </div>

      <MailPolicy kind={tab} />

      {tab === "thank_you" && (
        <ThankYouOps
          m={monitor}
          approvedCount={approvedCount}
          selected={[...checked]}
          onClearSelection={() => setChecked(new Set())}
          isHead={isHead}
          canEdit={canEdit}
          onDone={(msg) => {
            setToast(msg);
            router.refresh();
          }}
        />
      )}

      {tab !== "thank_you" && (rows.length > 0 || isIssueKind(tab)) && (
        <BatchOps
          scope={isIssueKind(tab) ? { kind: tab as "regular" | "newsletter", issueDate: currentIssue } : { kind: tab as "custom" | "answer", eventId: data.eventId }}
          stamp={batchStamp}
          approvedCount={batchApproved}
          selected={[...checked]}
          onClearSelection={() => setChecked(new Set())}
          isHead={isHead}
          onDone={(msg) => {
            setToast(msg);
            router.refresh();
          }}
        />
      )}

      {(tab === "custom" || tab === "answer") && (
        <AnswerPanel
          records={data.records}
          answers={data.answers}
          names={data.names}
          eventNames={Object.fromEntries(data.monitor.map((m) => [m.event_id, m.name]))}
          canEdit={canEdit}
          isHead={isHead}
          onApplied={(msg) => {
            setToast(msg);
            router.refresh();
          }}
        />
      )}

      {rows.length === 0 ? (
        <div className="rounded-xl border border-ds-line bg-ds-surface px-5 py-7 text-center text-[13px] text-ds-muted">
          {isIssueKind(tab) ? `${KIND_LABEL[tab]} 회차가 없습니다.` : tab === "answer" ? "이 행사에는 답변 메일 대상이 없습니다. 수신 미동의 질문자가 있으면 맞춤 연락 생성 때 함께 만들어집니다." : "이 행사에는 아직 초안이 없습니다."}
          {canEdit && tab !== "answer" && (!isIssueKind(tab) || currentIssue) && (
            <div className="mt-3">
              <button type="button" className={button.primary} disabled={busy} onClick={generate}>
                초안 생성
              </button>
            </div>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-[300px_minmax(0,1fr)_300px] items-start gap-4">
          <DraftList
            key={tab}
            rows={rows}
            names={data.names}
            summary={sum}
            selected={row?.key ?? null}
            filter={filter}
            onFilter={setFilter}
            onSelect={setSelectedKey}
            checkable={tab === "thank_you" ? !!monitor?.auto_send : true}
            checked={checked}
            onCheck={(id) =>
              setChecked((s) => {
                const n = new Set(s);
                if (n.has(id)) n.delete(id);
                else n.add(id);
                return n;
              })
            }
            onCheckAll={(ids, on) =>
              setChecked((s) => {
                const n = new Set(s);
                ids.forEach((id) => (on ? n.add(id) : n.delete(id)));
                return n;
              })
            }
          />
          <DraftEditor
            row={row}
            preview={preview}
            names={data.names}
            canEdit={canEdit}
            onSaved={() => {
              setToast("수정했습니다. 정책 검사를 다시 했고, 승인은 다시 받아야 합니다.");
              router.refresh();
            }}
            onGenerate={generate}
          />
          <div className="grid gap-4">
            <PolicyCheckCard draft={draft} />
            {historyKey && <HistoryCard history={history} />}
            <JudgementCard draft={draft} preview={preview} interest={interest} />
          </div>
        </div>
      )}

      {showPreview && preview && (
        <PreviewModal p={preview} participantId={draft?.participant_id ?? null} names={data.names} onClose={() => setShowPreview(false)} />
      )}
      {toast && (
        <div role="status" className="fixed right-7 bottom-7 z-50 max-w-[420px] rounded-[10px] bg-ds-strong px-[18px] py-3 text-[13px] text-white">
          {toast}
        </div>
      )}
    </>
  );
}
