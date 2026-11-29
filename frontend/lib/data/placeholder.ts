// Placeholder content for the Phase 5 homepage skeleton (D5).
// These are sample values only — real notices, events, committee members
// and gallery photos will be added in Phase 9 / Phase 14.

export interface LocalisedText {
  bn: string;
  en: string;
}

export interface NoticeItem {
  id: string;
  title: LocalisedText;
  date: string;
  isNew: boolean;
}

export interface EventItem {
  id: string;
  title: LocalisedText;
  date: string;
  venue: LocalisedText;
}

export interface CommitteeMember {
  position: LocalisedText;
  initials: string;
}

export const sampleStats = [
  { key: "students", value: "350+", labelKey: "statsStudents" },
  { key: "members", value: "120+", labelKey: "statsMembers" },
  { key: "events", value: "25+", labelKey: "statsEvents" },
  { key: "committees", value: "5", labelKey: "statsCommittees" },
] as const;

export const sampleNotices: NoticeItem[] = [
  {
    id: "notice-1",
    title: { bn: "নবীনবরণ অনুষ্ঠানের নোটিশ", en: "Notice: Freshers' Reception" },
    date: "2026-11-29",
    isNew: true,
  },
  {
    id: "notice-2",
    title: { bn: "সাধারণ সভার নোটিশ", en: "Notice: General Meeting" },
    date: "2026-11-25",
    isNew: true,
  },
  {
    id: "notice-3",
    title: { bn: "সদস্যপদ নবায়নের নোটিশ", en: "Notice: Membership Renewal" },
    date: "2026-11-20",
    isNew: false,
  },
];

export const sampleEvents: EventItem[] = [
  {
    id: "event-1",
    title: { bn: "নবীনবরণ ২০২৬", en: "Freshers' Reception 2026" },
    date: "2026-12-05",
    venue: { bn: "কেন্দ্রীয় অডিটোরিয়াম", en: "Central Auditorium" },
  },
  {
    id: "event-2",
    title: { bn: "বার্ষিক ক্রীড়া প্রতিযোগিতা", en: "Annual Sports Competition" },
    date: "2026-12-12",
    venue: { bn: "বিশ্ববিদ্যালয় মাঠ", en: "University Field" },
  },
  {
    id: "event-3",
    title: { bn: "সাংস্কৃতিক সন্ধ্যা", en: "Cultural Evening" },
    date: "2026-12-19",
    venue: { bn: "মুক্তমঞ্চ", en: "Muktamancha" },
  },
];

export const sampleCommittee: CommitteeMember[] = [
  { position: { bn: "সভাপতি", en: "President" }, initials: "সভা" },
  { position: { bn: "সাধারণ সম্পাদক", en: "General Secretary" }, initials: "সা.স" },
  { position: { bn: "সাংগঠনিক সম্পাদক", en: "Organizing Secretary" }, initials: "সাং" },
  { position: { bn: "অর্থ সম্পাদক", en: "Treasurer" }, initials: "অর্থ" },
];

export const sampleGallery = [
  { id: "photo-1", caption: { bn: "নবীনবরণ", en: "Freshers' Reception" } },
  { id: "photo-2", caption: { bn: "সাংস্কৃতিক অনুষ্ঠান", en: "Cultural Programme" } },
  { id: "photo-3", caption: { bn: "ক্রীড়া প্রতিযোগিতা", en: "Sports Competition" } },
  { id: "photo-4", caption: { bn: "সাধারণ সভা", en: "General Meeting" } },
];
