import Link from "next/link";

export default function ParticipantNotFound() {
  return (
    <div className="space-y-3 p-7 text-sm">
      <p>해당 참가자를 찾을 수 없습니다.</p>
      <Link href="/participants" className="text-ds-brand-600 underline">
        참가자 목록으로
      </Link>
    </div>
  );
}
