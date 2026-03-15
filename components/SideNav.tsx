import React from 'react';
import { View } from '../types';
import {
  BookOpenIcon,
  ChatBubbleIcon,
  PencilIcon,
  ClockIcon,
  ChartBarIcon,
  LogoutIcon,
} from './Icons';

interface SideNavProps {
  currentView: View;
  setCurrentView: (view: View) => void;
  onLogout: () => void;
  isLoggedIn?: boolean;
  onRequireLogin?: () => void;
}

const NavItem: React.FC<{
  view: View;
  label: string;
  icon: React.ReactElement<{ className?: string }>;
  currentView: View;
  onClick: (view: View) => void;
}> = ({ view, label, icon, currentView, onClick }) => (
  <li>
    <button
      onClick={() => onClick(view)}
      // 1. Increase vertical padding to make the button taller and easier to click
      className={`flex items-center w-full px-4 py-4 text-left rounded-lg transition-colors ${
        currentView === view
          ? 'bg-blue-100 text-blue-600 font-bold'
          : 'text-gray-600 hover:bg-gray-100'
      }`}
    >
      {/* 2. Enlarge the icon so it stands out more */}
      {React.cloneElement(icon, {
        className: `w-6 h-6 mr-4 ${icon.props.className || ''}`,
      })}
      {/* 3. Use a slightly larger font size (remove text-sm) */}
      <span className="font-medium">{label}</span>
    </button>
  </li>
);

const SideNav: React.FC<SideNavProps> = ({
  currentView,
  setCurrentView,
  onLogout,
  isLoggedIn,
  onRequireLogin,
}) => {
  return (
    // 2. Use a flex column layout so the logout/login button stays fixed at the bottom
    <aside className="w-64 bg-white border-r border-gray-200 flex flex-col p-4">
      <div className="flex items-center gap-3 px-2 mb-8">
        <BookOpenIcon className="w-8 h-8 text-blue-500" />
        <span className="text-xl font-bold text-gray-800">Maths Tutor</span>
      </div>

      {/* Navigation items */}
      <nav className="flex-1">
        <ul className="space-y-2">
          <NavItem
            view="chat"
            label="Chat Tutor"
            icon={<ChatBubbleIcon />}
            currentView={currentView}
            onClick={setCurrentView}
          />
          {isLoggedIn ? (
            <>
              <NavItem
                view="practice"
                label="Practice"
                icon={<PencilIcon />}
                currentView={currentView}
                onClick={setCurrentView}
              />
              <NavItem
                view="history"
                label="History"
                icon={<ClockIcon />}
                currentView={currentView}
                onClick={setCurrentView}
              />
              <NavItem
                view="dashboard"
                label="Dashboard"
                icon={<ChartBarIcon />}
                currentView={currentView}
                onClick={setCurrentView}
              />
              <NavItem
                view="syllabus"
                label="Syllabus Settings"
                icon={<BookOpenIcon />}
                currentView={currentView}
                onClick={setCurrentView}
              />
            </>
          ) : (
            <>
              <li>
                <button
                  onClick={() => onRequireLogin?.()}
                  // 4. Use consistent button styling for guest mode actions
                  className="flex items-center w-full px-4 py-4 text-left rounded-lg text-gray-400 cursor-pointer hover:text-blue-600 hover:bg-blue-50 transition-colors"
                >
                  {React.cloneElement(<PencilIcon />, { className: 'w-6 h-6 mr-4' })}
                  <span className="font-medium">Practice</span>
                </button>
              </li>
              <li>
                <button
                  onClick={() => onRequireLogin?.()}
                  className="flex items-center w-full px-4 py-4 text-left rounded-lg text-gray-400 cursor-pointer hover:text-blue-600 hover:bg-blue-50 transition-colors"
                >
                  {React.cloneElement(<ClockIcon />, { className: 'w-6 h-6 mr-4' })}
                  <span className="font-medium">History</span>
                </button>
              </li>
              <li>
                <button
                  onClick={() => onRequireLogin?.()}
                  className="flex items-center w-full px-4 py-4 text-left rounded-lg text-gray-400 cursor-pointer hover:text-blue-600 hover:bg-blue-50 transition-colors"
                >
                  {React.cloneElement(<ChartBarIcon />, { className: 'w-6 h-6 mr-4' })}
                  <span className="font-medium">Dashboard</span>
                </button>
              </li>
              <li>
                <button
                  onClick={() => onRequireLogin?.()}
                  className="flex items-center w-full px-4 py-4 text-left rounded-lg text-gray-400 cursor-pointer hover:text-blue-600 hover:bg-blue-50 transition-colors"
                >
                  {React.cloneElement(<BookOpenIcon />, { className: 'w-6 h-6 mr-4' })}
                  <span className="font-medium">Syllabus Settings</span>
                </button>
              </li>
            </>
          )}
        </ul>
      </nav>

      <div className="p-4">
        {isLoggedIn ? (
          <button
            onClick={onLogout}
            className="flex items-center w-full px-4 py-4 text-left rounded-lg text-gray-600 hover:bg-gray-100 transition-colors"
          >
            <LogoutIcon className="w-6 h-6 mr-4" />
            <span className="font-medium">Logout</span>
          </button>
        ) : (
          <button
            onClick={() => onRequireLogin?.()}
            className="flex items-center w-full px-4 py-4 text-left rounded-lg text-blue-600 hover:bg-blue-50 transition-colors"
          >
            <LogoutIcon className="w-6 h-6 mr-4 rotate-180" />
            <span className="font-medium">Login</span>
          </button>
        )}
      </div>
    </aside>
  );
};

export default SideNav;
