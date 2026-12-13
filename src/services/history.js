/**
 * Firestore-backed history service.
 *
 * Each user gets their own subcollection: users/{uid}/analyses.
 * Documents store only the metadata needed for history cards — never the
 * full all_files/file_tree blobs (Firestore 1MB doc limit, and the
 * dashboard re-runs the analysis when the user clicks "View" anyway).
 */
import {
  collection,
  getDocs,
  deleteDoc,
  doc,
  setDoc,
  query,
  orderBy,
  serverTimestamp,
} from 'firebase/firestore';
import { db } from '../firebase/config';

/**
 * Save a completed analysis to the user's history.
 * Fire-and-forget from the Dashboard — failures are logged, never thrown.
 *
 * @param {string} userId - Firebase Auth UID
 * @param {object} summary - The full summary result from the backend
 * @param {string} repoUrl - The original URL entered by the user
 */
export async function saveAnalysis(userId, summary, repoUrl) {
  try {
    // Use a deterministic document ID based on owner and repo name (e.g. "owner_repo")
    // to handle deduplication automatically via setDoc overwrite.
    const ownerName = (summary.owner || '').toLowerCase().trim();
    const repoName = (summary.repo || '').toLowerCase().trim();
    if (!ownerName || !repoName) return;

    const docId = `${ownerName}_${repoName}`;
    const analysisDocRef = doc(db, 'users', userId, 'analyses', docId);

    const docData = {
      owner: summary.owner || '',
      repo: summary.repo || '',
      repoUrl: repoUrl || `https://github.com/${summary.owner}/${summary.repo}`,
      techStack: summary.tech_stack || [],
      filesAnalyzed: summary.files_analyzed || 0,
      architecture: summary.architecture || '',
      motive: summary.motive || '',
      narrative: summary.narrative || '',
      keyFiles: summary.key_files || [],
      entryPoints: summary.entry_points || [],
      notablePatterns: summary.notable_patterns || [],
      potentialIssues: summary.potential_issues || [],
      security: summary.security || null,
      fileTree: summary.file_tree || [],
      structure: summary.structure || '',
      jobId: summary.job_id || '',
      branch: summary.branch || '',
      analyzedAt: serverTimestamp(),
    };

    try {
      await setDoc(analysisDocRef, docData);
    } catch (sizeErr) {
      // If the file tree makes the document exceed the 1MB limit,
      // save a stripped version without the file tree/structure.
      console.warn('Document exceeds size limit, saving without file tree:', sizeErr);
      docData.fileTree = [];
      docData.structure = '[File tree too large for cached view]';
      await setDoc(analysisDocRef, docData);
    }
    
    console.log('Successfully saved analysis to history:', docId);
  } catch (err) {
    console.error('Failed to save analysis to history:', err);
  }
}

/**
 * Fetch the user's analysis history, newest first.
 * @param {string} userId
 * @returns {Promise<Array<{id: string, ...}>>}
 */
export async function getHistory(userId) {
  const analysesRef = collection(db, 'users', userId, 'analyses');
  const q = query(analysesRef, orderBy('analyzedAt', 'desc'));
  const snapshot = await getDocs(q);
  return snapshot.docs.map((d) => ({ id: d.id, ...d.data() }));
}

/**
 * Delete a single history entry.
 * @param {string} userId
 * @param {string} docId
 */
export async function deleteAnalysis(userId, docId) {
  const docRef = doc(db, 'users', userId, 'analyses', docId);
  await deleteDoc(docRef);
}
