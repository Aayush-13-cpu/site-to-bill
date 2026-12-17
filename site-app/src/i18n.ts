// Field labels in Nepali and English (PRD §2). English text is the key, so a missing translation falls back to English.
// Wording needs a check by a native-speaking site engineer (PROGRESS_B.md).
const ne: Record<string, string> = {
  'Daily report': 'दैनिक प्रतिवेदन', 'Request material': 'सामग्री माग', Home: 'गृह', Report: 'प्रतिवेदन', Requests: 'मागहरू', More: 'थप',
  Approvals: 'स्वीकृति', "Today's progress": 'आजको प्रगति', 'Materials on site': 'साइटमा सामग्री', 'Machines today': 'आजका मेसिन',
  'Needs attention': 'ध्यान दिनुहोस्', Work: 'काम', Labour: 'कामदार', Machines: 'मेसिन', Photos: 'फोटो', Weather: 'मौसम',
  Clear: 'सफा', Cloudy: 'बादल', Rain: 'वर्षा', Done: 'भएको', 'Save draft': 'मस्यौदा राख्नुहोस्', 'Create issue request': 'निकासी माग गर्नुहोस्',
  'Suggested materials from this work': 'यो कामका लागि सामग्री', 'For work item': 'कामको नाम', 'Needed by': 'कहिलेसम्म', Priority: 'प्राथमिकता',
  Normal: 'साधारण', Urgent: 'जरुरी', 'Add another item': 'अर्को सामग्री थप्नुहोस्', 'Note for approver (optional)': 'स्वीकृत गर्नेलाई टिप्पणी',
  'Send for approval': 'स्वीकृतिका लागि पठाउनुहोस्', 'Send report': 'प्रतिवेदन पठाउनुहोस्', Quantity: 'परिमाण', Location: 'स्थान', Trade: 'सीप',
  Worker: 'कामदार', Workers: 'कामदार संख्या', Overtime: 'ओभरटाइम', Delays: 'ढिलाइ', Cause: 'कारण', Remarks: 'कैफियत', Approve: 'स्वीकृत', Reject: 'अस्वीकृत',
  Language: 'भाषा', Project: 'आयोजना', Material: 'सामग्री', Synced: 'पठाइयो', 'Offline · will sync': 'अफलाइन · पछि जान्छ',
}
let lang: 'en' | 'ne' = 'en'
export const setLang = (next: 'en' | 'ne') => void (lang = next)
export const getLang = () => lang
export const t = (text: string) => (lang === 'ne' ? ne[text] ?? text : text)
export const nepali = (text: string) => ne[text]
