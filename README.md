# Automated Leave Management System

**Project ID:** P12  
**Course:** UE23CS341A  
**Academic Year:** 2025  
**Semester:** 5th Sem  
**Campus:** RR  
**Branch:** CSE  
**Section:** J  
**Team:** git.ignore

## 📋 Project Description

A leave management system - manage applying/approving leaves and different types of leave.

This repository contains the source code and documentation for the Automated Leave Management System project, developed as part of the UE23CS341A course at PES University.

## 🧑‍💻 Development Team (git.ignore)

- [@kelyonnnn17](https://github.com/kelyonnnn17) - Scrum Master
- [@SrishK](https://github.com/SrishK) - Developer Team
- [@Siya-Moghe](https://github.com/Siya-Moghe) - Developer Team
- [@sumeettummarmatti](https://github.com/sumeettummarmatti) - Developer Team

## 👨‍🏫 Teaching Assistant

- [@amritaak06](https://github.com/amritaak06)

## 👨‍⚖️ Faculty Supervisor

- [@mhradhika](https://github.com/mhradhika)


## 🚀 Getting Started

### Prerequisites
- Python 3.8 or higher
- PostgreSQL database
- pip (Python package manager)

### Installation
1. Clone the repository
   ```bash
   git clone https://github.com/pestechnology/PESU_RR_CSE_J_P12_Automated_Leave_Management_System_git-ignore.git
   cd PESU_RR_CSE_J_P12_Automated_Leave_Management_System_git-ignore
   ```

2. Install dependencies
   ```bash
   pip install -r requirements.txt
   ```

3. Set up the database
   ```bash
   cd lms
   python manage.py migrate
   ```

4. Run the application
   ```bash
   python manage.py runserver
   ```

## 📁 Project Structure

```
PESU_RR_CSE_J_P12_Automated_Leave_Management_System_git-ignore/
├── lms/                # Django project source code
│   ├── accounts/       # User authentication and account management
│   ├── hr/             # HR module
│   ├── leave_management/  # Leave request and management
│   ├── manager_dashboard/  # Manager dashboard features
│   ├── templates/      # HTML templates
│   └── manage.py       # Django management script
├── tests/              # Test files
├── requirements.txt    # Python dependencies
├── README.md          # This file
└── ...
```

## 🛠️ Development Guidelines

### Branching Strategy
- `main`: Production-ready code
- `develop`: Development branch
- `feature/*`: Feature branches
- `bugfix/*`: Bug fix branches

### Commit Messages
Follow conventional commit format:
- `feat:` New features
- `fix:` Bug fixes
- `docs:` Documentation changes
- `style:` Code style changes
- `refactor:` Code refactoring
- `test:` Test-related changes

### Code Review Process
1. Create feature branch from `develop`
2. Make changes and commit
3. Create Pull Request to `develop`
4. Request review from team members
5. Merge after approval

## 📚 Documentation

- [API Documentation](docs/api.md)
- [User Guide](docs/user-guide.md)
- [Developer Guide](docs/developer-guide.md)

## 🧪 Testing

```bash
cd lms
# Run tests
python manage.py test
python manage.py test --keepdb #if db generation isnt needed 

# Run tests with coverage
coverage run --source='.' manage.py test
coverage report
```

## 📄 License

This project is developed for educational purposes as part of the PES University UE23CS341A curriculum.

---

**Course:** UE23CS341A  
**Institution:** PES University  
**Academic Year:** 2025  
**Semester:** 5th Sem
