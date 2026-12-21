/**
 * Centralized icon exports with semantic Crossbill naming.
 * All MUI icons are re-exported here with domain-specific names.
 */

// Navigation icons
export {
  ArrowBack as ArrowBackIcon,
  ArrowForward as ArrowForwardIcon,
  Close as CloseIcon,
  ExpandMore as ExpandMoreIcon,
  OpenInNew as ExternalLinkIcon,
  FilterList as FilterListIcon,
  Home as HomeIcon,
  LibraryBooks as LibraryIcon,
  MoreVert as ManageIcon,
  Menu as MenuIcon,
  MoreHoriz as MoreIcon,
  // Chevrons, not arrows: these turn a page inside the book, where the arrows
  // above mean going somewhere else in the app.
  ChevronRight as NextPageIcon,
  ChevronLeft as PreviousPageIcon,
  KeyboardArrowUp as ScrollToTopIcon,
  Search as SearchIcon,
  Tune as SidebarIcon,
} from '@mui/icons-material';

// Content icons
export {
  MenuBook as BookCoverIcon,
  Bookmark as BookmarkFilledIcon,
  BookmarkBorder as BookmarkIcon,
  CalendarMonthRounded as CalendarIcon,
  List as ChapterListIcon,
  StyleOutlined as FlashcardsIcon,
  // One glyph, one name: the quote mark on a card and the Highlights nav item
  // are the same idea, and `MenuBook` now means only "a book".
  FormatQuote as HighlightsIcon,
  Notes as NotesIcon,
  // Page turns left before the chapter ends, in the reader's footer.
  Redo as PagesLeftIcon,
  PaletteOutlined as PaletteIcon,
  // Reading the book here in the browser, not a session read on a device.
  ChromeReaderMode as ReaderIcon,
  Psychology as ReflectionIcon,
  SchoolOutlined as ReviewIcon,
  Equalizer as StatisticsIcon,
  LocalOffer as TagIcon,
} from '@mui/icons-material';

// Action icons
export {
  AutoAwesome as AIIcon,
  Check as AcceptIcon,
  Add as AddIcon,
  ContentCopy as CopyIcon,
  Delete as DeleteIcon,
  ForumOutlined as DiscussionIcon,
  ArrowDropDown as DropdownIcon,
  Edit as EditIcon,
  PlaylistAdd as EditTagsIcon,
  TextIncrease as LargerTextIcon,
  Link as LinkIcon,
  LinkOff as LinkOffIcon,
  NoteAdd as NoteAddIcon,
  QuizOutlined as QuizIcon,
  Refresh as RegenerateIcon,
  Close as RejectIcon,
  Replay as RetryIcon,
  Check as SelectedIcon,
  Send as SendIcon,
  TextDecrease as SmallerTextIcon,
  SwapVert as SortIcon,
  PauseCircleOutlined as SuspendIcon,
  PlayCircleOutlined as UnsuspendIcon,
  UploadFile as UploadIcon,
} from '@mui/icons-material';

// User/System icons
export {
  AccountCircle as AccountIcon,
  Logout as LogoutIcon,
  Settings as SettingsIcon,
} from '@mui/icons-material';

// E-reader sync icons
export { PhonelinkOff as WithheldIcon } from '@mui/icons-material';

// Reading stage icons
export { Check as ReadingDoneIcon, Timelapse as ReadingInProgressIcon } from '@mui/icons-material';

// Chapter Digest question icons. Not `QuizIcon`, which starts a quiz AI Chat Session.
export {
  TaskAlt as DigestQuestionsAnsweredIcon,
  HelpOutlineOutlined as DigestQuestionsUnansweredIcon,
} from '@mui/icons-material';

// Date/Time icons
export { CalendarMonth as DateIcon } from '@mui/icons-material';
