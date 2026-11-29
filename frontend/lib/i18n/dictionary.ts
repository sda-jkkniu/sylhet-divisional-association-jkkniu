export type Language = "bn" | "en";

export const LANGUAGE_STORAGE_KEY = "sda-language";

export const dictionary = {
  bn: {
    orgName: "সিলেট বিভাগীয় সমিতি",
    orgShort: "জাককানইবি",
    nav: {
      home: "হোম",
      about: "আমাদের সম্পর্কে",
      students: "শিক্ষার্থী",
      committee: "কার্যনির্বাহী কমিটি",
      events: "ইভেন্ট",
      notices: "নোটিশ",
      news: "খবর",
      gallery: "গ্যালারি",
      membership: "সদস্যপদ",
      status: "স্ট্যাটাস দেখুন",
      contact: "যোগাযোগ",
    },
    login: "লগইন",
    apply: "সদস্য হও",
    menu: "মেনু",
    closeMenu: "মেনু বন্ধ করুন",
    footerAboutTitle: "সিলেট বিভাগীয় সমিতি",
    footerAboutText:
      "জাতীয় কবি কাজী নজরুল ইসলাম বিশ্ববিদ্যালয়ের সিলেট বিভাগের শিক্ষার্থীদের সংগঠন।",
    footerLinksTitle: "দ্রুত লিংক",
    footerContactTitle: "যোগাযোগ",
    footerContactAddress: "জাতীয় কবি কাজী নজরুল ইসলাম বিশ্ববিদ্যালয়, ত্রিশাল, ময়মনসিংহ",
    footerRights: "সর্বস্বত্ব সংরক্ষিত।",
  },
  en: {
    orgName: "Sylhet Divisional Association",
    orgShort: "JKKNIU",
    nav: {
      home: "Home",
      about: "About Us",
      students: "Students",
      committee: "Executive Committee",
      events: "Events",
      notices: "Notices",
      news: "News",
      gallery: "Gallery",
      membership: "Membership",
      status: "Check Status",
      contact: "Contact",
    },
    login: "Login",
    apply: "Become a Member",
    menu: "Menu",
    closeMenu: "Close menu",
    footerAboutTitle: "Sylhet Divisional Association",
    footerAboutText:
      "The association of students from Sylhet Division at Jatiya Kabi Kazi Nazrul Islam University.",
    footerLinksTitle: "Quick Links",
    footerContactTitle: "Contact",
    footerContactAddress:
      "Jatiya Kabi Kazi Nazrul Islam University, Trishal, Mymensingh",
    footerRights: "All rights reserved.",
  },
} as const;

export type Dictionary = (typeof dictionary)[Language];
