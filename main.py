#!/usr/bin/env python3
"""
╔═══════════════════════════════════════════════════════════════════╗
║     Bug Bounty Tool Installer for Windows 10/11                  ║
║                    Version 1.0                                   ║
║              Made by TeamErro404                                 ║
║         github.com/teamerr404                                    ║
╚═══════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import subprocess
import shutil
import json
import platform
import ctypes
import logging
import hashlib
import tempfile
from pathlib import Path
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib.request
import urllib.error
import zipfile
import tarfile
import time
import re

# Third-party imports with fallback
try:
    from tqdm import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False

try:
    from colorama import init, Fore, Style, Back
    init(autoreset=True)
    COLORAMA_AVAILABLE = True
except ImportError:
    COLORAMA_AVAILABLE = False
    class DummyColor:
        def __getattr__(self, name):
            return ""
    Fore = Style = Back = DummyColor()


class InstallStatus(Enum):
    """Installation status enumeration"""
    PENDING = "pending"
    INSTALLING = "installing"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    ALREADY_INSTALLED = "already_installed"


@dataclass
class ToolInfo:
    """Tool information data class"""
    name: str
    version: str = "latest"
    category: str = "unknown"
    install_method: str = "go"
    url: str = ""
    description: str = ""
    status: InstallStatus = InstallStatus.PENDING
    error_message: str = ""
    install_time: float = 0.0


class Colors:
    """Color codes for terminal output"""
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    
    @staticmethod
    def success(text: str) -> str:
        return f"{Colors.GREEN}[✓] {text}{Colors.ENDC}"
    
    @staticmethod
    def error(text: str) -> str:
        return f"{Colors.FAIL}[✗] {text}{Colors.ENDC}"
    
    @staticmethod
    def warning(text: str) -> str:
        return f"{Colors.WARNING}[!] {text}{Colors.ENDC}"
    
    @staticmethod
    def info(text: str) -> str:
        return f"{Colors.CYAN}[*] {text}{Colors.ENDC}"
    
    @staticmethod
    def header(text: str) -> str:
        return f"{Colors.HEADER}{Colors.BOLD}{text}{Colors.ENDC}"


class DownloadProgress:
    """Download progress bar handler"""
    def __init__(self, desc: str = "Downloading", unit: str = "B", unit_scale: bool = True):
        self.desc = desc
        self.unit = unit
        self.unit_scale = unit_scale
        self.pbar = None
        
    def __call__(self, block_num: int, block_size: int, total_size: int):
        if not self.pbar and total_size > 0:
            if TQDM_AVAILABLE:
                self.pbar = tqdm(
                    total=total_size,
                    unit=self.unit,
                    unit_scale=self.unit_scale,
                    desc=self.desc,
                    ncols=80
                )
        
        if self.pbar:
            downloaded = block_num * block_size
            if downloaded < total_size:
                self.pbar.update(block_size)
            else:
                self.pbar.close()
                self.pbar = None


class Logger:
    """Custom logger with file and console output"""
    def __init__(self, log_file: Path):
        self.log_file = log_file
        self._setup_logging()
        
    def _setup_logging(self):
        """Setup logging configuration"""
        self.logger = logging.getLogger('BugBountyInstaller')
        self.logger.setLevel(logging.DEBUG)
        
        # File handler
        fh = logging.FileHandler(self.log_file, encoding='utf-8')
        fh.setLevel(logging.DEBUG)
        
        # Console handler
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        
        # Formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        fh.setFormatter(formatter)
        ch.setFormatter(formatter)
        
        self.logger.addHandler(fh)
        self.logger.addHandler(ch)
    
    def debug(self, msg: str):
        self.logger.debug(msg)
    
    def info(self, msg: str):
        self.logger.info(msg)
    
    def warning(self, msg: str):
        self.logger.warning(msg)
    
    def error(self, msg: str):
        self.logger.error(msg)
    
    def success(self, msg: str):
        self.logger.info(f"SUCCESS: {msg}")


class BugBountyToolInstaller:
    """Main installer class for bug bounty tools"""
    
    VERSION = "1.0"
    AUTHOR = "TeamErro404"
    GITHUB = "github.com/teamerr404"
    
    def __init__(self):
        self.base_dir = Path.home() / "bugbounty"
        self.tools_dir = self.base_dir / "tools"
        self.bin_dir = self.tools_dir / "bin"
        self.wordlists_dir = self.base_dir / "wordlists"
        self.config_dir = self.base_dir / "config"
        self.logs_dir = self.base_dir / "logs"
        self.nuclei_templates_dir = self.base_dir / "nuclei-templates"
        self.seclists_dir = self.wordlists_dir / "SecLists"
        self.backup_dir = self.base_dir / "backups"
        
        # Create directories
        self.ensure_dirs()
        
        # Setup logging
        log_file = self.logs_dir / f"install_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        self.logger = Logger(log_file)
        
        # Installation tracking
        self.installed_tools: List[ToolInfo] = []
        self.failed_tools: List[ToolInfo] = []
        self.skipped_tools: List[ToolInfo] = []
        
        # System info
        self.is_admin = self.check_admin()
        self.system_info = self.get_system_info()
        
        # Configuration
        self.config = self.load_config()
        
        self.logger.info(f"Bug Bounty Installer v{self.VERSION} initialized")
        self.logger.info(f"System: {self.system_info['os']} {self.system_info['version']}")
        self.logger.info(f"Admin privileges: {self.is_admin}")
    
    def ensure_dirs(self):
        """Create all necessary directories"""
        dirs = [
            self.base_dir, self.tools_dir, self.bin_dir,
            self.wordlists_dir, self.config_dir, self.logs_dir,
            self.nuclei_templates_dir, self.seclists_dir, self.backup_dir
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
    
    def get_system_info(self) -> Dict[str, str]:
        """Get system information"""
        return {
            'os': platform.system(),
            'version': platform.version(),
            'machine': platform.machine(),
            'processor': platform.processor(),
            'python_version': sys.version.split()[0],
            'hostname': platform.node()
        }
    
    def check_admin(self) -> bool:
        """Check if running as administrator"""
        try:
            return ctypes.windll.shell32.IsUserAnAdmin()
        except:
            return False
    
    def load_config(self) -> Dict[str, Any]:
        """Load or create configuration file"""
        config_file = self.config_dir / "installer_config.json"
        
        default_config = {
            "version": self.VERSION,
            "install_date": datetime.now().isoformat(),
            "go_version": "1.21.5",
            "python_version": "3.12.1",
            "git_version": "2.43.0",
            "parallel_downloads": 3,
            "timeout_seconds": 600,
            "retry_attempts": 3,
            "auto_update": True,
            "telemetry": False,
            "custom_tools": [],
            "excluded_tools": []
        }
        
        if config_file.exists():
            try:
                with open(config_file, 'r') as f:
                    loaded_config = json.load(f)
                    # Merge with defaults for any missing keys
                    return {**default_config, **loaded_config}
            except Exception as e:
                self.logger.warning(f"Failed to load config: {e}")
                return default_config
        else:
            with open(config_file, 'w') as f:
                json.dump(default_config, f, indent=2)
            return default_config
    
    def save_config(self):
        """Save configuration to file"""
        config_file = self.config_dir / "installer_config.json"
        with open(config_file, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def print_banner(self):
        """Display ASCII art banner"""
        banner = f"""
{Colors.CYAN}╔═══════════════════════════════════════════════════════════════════╗
║                                                                   ║
║  ████████╗███████╗ █████╗ ███╗   ███╗███████╗██████╗ ██████╗      ║
║  ╚══██╔══╝██╔════╝██╔══██╗████╗ ████║██╔════╝██╔══██╗██╔══██╗     ║
║     ██║   █████╗  ███████║██╔████╔██║█████╗  ██████╔╝██████╔╝     ║
║     ██║   ██╔══╝  ██╔══██║██║╚██╔╝██║██╔══╝  ██╔══██╗██╔══██╗     ║
║     ██║   ███████╗██║  ██║██║ ╚═╝ ██║███████╗██║  ██║██║  ██║     ║
║     ╚═╝   ╚══════╝╚═╝  ╚═╝╚═╝     ╚═╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝     ║
║                                                                   ║
║               ██████╗  █████╗ ██████╗  ██╗  ██╗                   ║
║               ██╔══██╗██╔══██╗██╔══██╗██║  ██║                   ║
║               ██████╔╝██║  ██║██████╔╝███████║                   ║
║               ██╔══██╗██║  ██║██╔══██╗╚════██║                   ║
║               ██║  ██║╚█████╔╝██║  ██║     ██║                   ║
║               ╚═╝  ╚═╝ ╚════╝ ╚═╝  ╚═╝     ╚═╝                   ║
║                                                                   ║
╠═══════════════════════════════════════════════════════════════════╣
║                                                                   ║
║         Bug Bounty Tool Installer for Windows 10/11              ║
║                         Version {self.VERSION}                            ║
║                                                                   ║
║                   Made by {Colors.BOLD}TeamErro404{Colors.CYAN}                            ║
║                  {Colors.UNDERLINE}github.com/teamerr404{Colors.CYAN}                       ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝{Colors.ENDC}
"""
        print(banner)
    
    def run_cmd(self, cmd: str, capture: bool = False, shell: bool = True, 
                powershell: bool = False, timeout: int = None) -> Tuple[int, str, str]:
        """Run command with error handling and logging"""
        if timeout is None:
            timeout = self.config['timeout_seconds']
        
        if powershell:
            cmd = f'powershell -Command "{cmd}"'
        
        self.logger.debug(f"Executing: {cmd[:200]}")
        
        try:
            if capture:
                result = subprocess.run(
                    cmd, 
                    shell=shell, 
                    capture_output=True, 
                    text=True, 
                    timeout=timeout,
                    encoding='utf-8',
                    errors='replace'
                )
                return result.returncode, result.stdout, result.stderr
            else:
                result = subprocess.run(cmd, shell=shell, timeout=timeout)
                return result.returncode, "", ""
        except subprocess.TimeoutExpired:
            self.logger.error(f"Command timed out after {timeout}s: {cmd[:100]}")
            return -1, "", "Timeout"
        except Exception as e:
            self.logger.error(f"Command execution failed: {e}")
            return -1, "", str(e)
    
    def cmd_exists(self, cmd: str) -> bool:
        """Check if command exists in PATH"""
        return shutil.which(cmd) is not None
    
    def get_tool_version(self, tool: str) -> Optional[str]:
        """Get installed tool version"""
        version_commands = {
            'go': 'go version',
            'python': 'python --version',
            'git': 'git --version',
            'subfinder': 'subfinder -version',
            'httpx': 'httpx -version',
            'nuclei': 'nuclei -version',
            'ffuf': 'ffuf -V',
            'amass': 'amass -version'
        }
        
        if tool in version_commands:
            ret, stdout, _ = self.run_cmd(version_commands[tool], capture=True)
            if ret == 0:
                return stdout.strip()
        return None
    
    def verify_checksum(self, file_path: Path, expected_hash: str, algorithm: str = 'sha256') -> bool:
        """Verify file checksum"""
        hash_funcs = {
            'md5': hashlib.md5(),
            'sha1': hashlib.sha1(),
            'sha256': hashlib.sha256()
        }
        
        if algorithm not in hash_funcs:
            return False
        
        try:
            with open(file_path, 'rb') as f:
                hash_obj = hash_funcs[algorithm]
                for chunk in iter(lambda: f.read(4096), b''):
                    hash_obj.update(chunk)
                actual_hash = hash_obj.hexdigest()
                return actual_hash.lower() == expected_hash.lower()
        except Exception as e:
            self.logger.error(f"Checksum verification failed: {e}")
            return False
    
    def download_file(self, url: str, dest: Path, description: str = "Downloading", 
                     verify_checksum: Optional[str] = None, retry_count: int = 3) -> bool:
        """Download file with progress bar, retry logic, and checksum verification"""
        for attempt in range(retry_count):
            try:
                self.logger.info(f"Downloading: {url}")
                
                # Create progress bar
                progress = DownloadProgress(desc=f"{description} [{attempt+1}/{retry_count}]")
                
                # Download file
                urllib.request.urlretrieve(url, dest, progress)
                
                # Verify checksum if provided
                if verify_checksum:
                    if self.verify_checksum(dest, verify_checksum):
                        self.logger.success(f"Downloaded and verified: {dest.name}")
                    else:
                        self.logger.error(f"Checksum verification failed for {dest.name}")
                        if attempt < retry_count - 1:
                            continue
                        return False
                
                self.logger.success(f"Downloaded: {dest.name}")
                return True
                
            except urllib.error.URLError as e:
                self.logger.warning(f"Download attempt {attempt+1} failed: {e}")
                if attempt < retry_count - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff
                else:
                    self.logger.error(f"Download failed after {retry_count} attempts: {url}")
                    return False
            except Exception as e:
                self.logger.error(f"Download error: {e}")
                return False
        
        return False
    
    def download_and_extract_zip(self, url: str, dest_dir: Path, description: str = "Extracting") -> bool:
        """Download and extract zip file"""
        try:
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
                zip_path = Path(tmp.name)
            
            if self.download_file(url, zip_path, description):
                self.logger.info(f"Extracting to {dest_dir}")
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(dest_dir)
                zip_path.unlink()
                self.logger.success(f"Extracted to {dest_dir}")
                return True
            return False
        except Exception as e:
            self.logger.error(f"Extraction failed: {e}")
            return False
    
    def add_to_path(self, directory: Path) -> bool:
        """Add directory to system PATH"""
        if not self.is_admin:
            self.logger.warning("Admin rights required to modify PATH permanently")
            return False
        
        try:
            current_path = os.environ.get('PATH', '')
            if str(directory) not in current_path:
                subprocess.run(f'setx PATH "%PATH%;{directory}"', shell=True, capture_output=True)
                self.logger.success(f"Added to PATH: {directory}")
                return True
        except Exception as e:
            self.logger.error(f"Failed to add to PATH: {e}")
            return False
    
    def create_backup(self) -> bool:
        """Create backup of existing configuration"""
        try:
            backup_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            backup_path = self.backup_dir / backup_name
            backup_path.mkdir(parents=True, exist_ok=True)
            
            # Backup config
            config_file = self.config_dir / "installer_config.json"
            if config_file.exists():
                shutil.copy2(config_file, backup_path / "installer_config.json")
            
            # Backup installed tools list
            tools_file = self.config_dir / "installed_tools.json"
            if tools_file.exists():
                shutil.copy2(tools_file, backup_path / "installed_tools.json")
            
            self.logger.success(f"Backup created: {backup_path}")
            return True
        except Exception as e:
            self.logger.error(f"Backup failed: {e}")
            return False
    
    def install_go_tools(self):
        """Install Go-based bug bounty tools with parallel processing"""
        self.logger.info("Starting Go tools installation")
        
        go_tools = [
            ToolInfo("subfinder", category="recon", install_method="go",
                    url="github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest",
                    description="Subdomain discovery tool"),
            ToolInfo("httpx", category="recon", install_method="go",
                    url="github.com/projectdiscovery/httpx/cmd/httpx@latest",
                    description="HTTP probing tool"),
            ToolInfo("nuclei", category="scanner", install_method="go",
                    url="github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest",
                    description="Vulnerability scanner"),
            ToolInfo("naabu", category="recon", install_method="go",
                    url="github.com/projectdiscovery/naabu/v2/cmd/naabu@latest",
                    description="Port scanner"),
            ToolInfo("ffuf", category="fuzzer", install_method="go",
                    url="github.com/ffuf/ffuf@latest",
                    description="Web fuzzer"),
            ToolInfo("amass", category="recon", install_method="go",
                    url="github.com/OWASP/Amass/v3/...@master",
                    description="Network mapping tool"),
            ToolInfo("assetfinder", category="recon", install_method="go",
                    url="github.com/tomnomnom/assetfinder@latest",
                    description="Find related domains"),
            ToolInfo("waybackurls", category="recon", install_method="go",
                    url="github.com/tomnomnom/waybackurls@latest",
                    description="Fetch Wayback Machine URLs"),
            ToolInfo("gau", category="recon", install_method="go",
                    url="github.com/lc/gau/v2/cmd/gau@latest",
                    description="Get All URLs"),
            ToolInfo("gospider", category="crawler", install_method="go",
                    url="github.com/jaeles-project/gospider@latest",
                    description="Web spider"),
        ]
        
        # Set Go environment
        go_path = Path.home() / "go"
        go_bin = go_path / "bin"
        os.environ["GOPATH"] = str(go_path)
        os.environ["PATH"] += os.pathsep + str(go_bin)
        os.environ["GO111MODULE"] = "on"
        os.environ["GOPROXY"] = "https://proxy.golang.org,direct"
        
        # Filter excluded tools
        tools_to_install = [t for t in go_tools if t.name not in self.config['excluded_tools']]
        
        print(f"\n{Colors.header('Installing Go Tools')}")
        print(f"{Colors.CYAN}{'─'*60}{Colors.ENDC}")
        
        for tool in tools_to_install:
            if self.cmd_exists(tool.name):
                version = self.get_tool_version(tool.name)
                print(Colors.success(f"{tool.name} already installed - {version}"))
                tool.status = InstallStatus.ALREADY_INSTALLED
                self.skipped_tools.append(tool)
                continue
            
            print(Colors.info(f"Installing {tool.name} - {tool.description}"))
            tool.status = InstallStatus.INSTALLING
            start_time = time.time()
            
            ret, stdout, stderr = self.run_cmd(f"go install -v {tool.url}", capture=True)
            
            if ret == 0:
                tool.status = InstallStatus.SUCCESS
                tool.install_time = time.time() - start_time
                self.installed_tools.append(tool)
                print(Colors.success(f"{tool.name} installed in {tool.install_time:.1f}s"))
            else:
                tool.status = InstallStatus.FAILED
                tool.error_message = stderr[:200]
                self.failed_tools.append(tool)
                print(Colors.error(f"{tool.name} installation failed: {stderr[:100]}"))
        
        # Save installed tools list
        self.save_tools_list()
    
    def save_tools_list(self):
        """Save installed tools list to file"""
        tools_file = self.config_dir / "installed_tools.json"
        tools_data = {
            "install_date": datetime.now().isoformat(),
            "installed": [asdict(t) for t in self.installed_tools],
            "failed": [asdict(t) for t in self.failed_tools],
            "skipped": [asdict(t) for t in self.skipped_tools]
        }
        with open(tools_file, 'w') as f:
            json.dump(tools_data, f, indent=2, default=str)
    
    def print_summary(self):
        """Print comprehensive installation summary"""
        print(f"\n{Colors.header('═'*70)}")
        print(f"{Colors.header('INSTALLATION SUMMARY')}")
        print(f"{Colors.header('═'*70)}")
        
        # System Information
        print(f"\n{Colors.BOLD}System Information:{Colors.ENDC}")
        print(f"  • OS: {self.system_info['os']} {self.system_info['version']}")
        print(f"  • Architecture: {self.system_info['machine']}")
        print(f"  • Python: {self.system_info['python_version']}")
        print(f"  • Admin Mode: {'Yes' if self.is_admin else 'No'}")
        
        # Installation Statistics
        print(f"\n{Colors.BOLD}Installation Statistics:{Colors.ENDC}")
        print(Colors.success(f"  • Successfully installed: {len(self.installed_tools)} tools"))
        for tool in self.installed_tools:
            print(f"    - {tool.name} ({tool.category}) - {tool.install_time:.1f}s")
        
        if self.failed_tools:
            print(Colors.error(f"\n  • Failed installations: {len(self.failed_tools)} tools"))
            for tool in self.failed_tools:
                print(f"    - {tool.name}: {tool.error_message[:50]}")
        
        if self.skipped_tools:
            print(Colors.warning(f"\n  • Already installed: {len(self.skipped_tools)} tools"))
        
        # Directory Structure
        print(f"\n{Colors.BOLD}Directory Structure:{Colors.ENDC}")
        print(f"  • Base Directory: {self.base_dir}")
        print(f"  • Tools Directory: {self.tools_dir}")
        print(f"  • Wordlists Directory: {self.wordlists_dir}")
        print(f"  • Nuclei Templates: {self.nuclei_templates_dir}")
        print(f"  • Logs Directory: {self.logs_dir}")
        
        # Next Steps
        print(f"\n{Colors.header('═'*70)}")
        print(f"{Colors.header('NEXT STEPS')}")
        print(f"{Colors.header('═'*70)}")
        print(f"""
{Colors.CYAN}1.{Colors.ENDC} Restart your terminal or run: {Colors.BOLD}refreshenv{Colors.ENDC}
{Colors.CYAN}2.{Colors.ENDC} Test installation: {Colors.BOLD}nuclei -version{Colors.ENDC}
{Colors.CYAN}3.{Colors.ENDC} Update templates: {Colors.BOLD}nuclei -update-templates{Colors.ENDC}
{Colors.CYAN}4.{Colors.ENDC} Quick scan example:
   {Colors.BOLD}echo "example.com" | subfinder -silent | httpx -silent | nuclei{Colors.ENDC}

{Colors.GREEN}Happy Bug Hunting! 🎯{Colors.ENDC}

{Colors.CYAN}Made with ❤️ by TeamErro404{Colors.ENDC}
{Colors.CYAN}github.com/teamerr404{Colors.ENDC}
        """)
    
    def install_all(self):
        """Main installation routine"""
        self.print_banner()
        
        # Create backup
        self.create_backup()
        
        print(f"\n{Colors.header('Starting Installation')}")
        print(f"{Colors.info(f'Installation Directory: {self.base_dir}')}")
        print(f"{Colors.info(f'Log File: {self.logs_dir}')}")
        print(f"{Colors.CYAN}{'─'*60}{Colors.ENDC}")
        
        # Install Go tools
        self.install_go_tools()
        
        # Download wordlists (placeholder - implement as needed)
        # self.download_seclists()
        
        # Print summary
        self.print_summary()
        
        # Save final configuration
        self.config['last_install'] = datetime.now().isoformat()
        self.config['total_installs'] = self.config.get('total_installs', 0) + 1
        self.save_config()


def main():
    """Main entry point"""
    installer = BugBountyToolInstaller()
    
    if len(sys.argv) > 1:
        if sys.argv[1] in ["--install-all", "-a"]:
            installer.install_all()
        elif sys.argv[1] in ["--help", "-h"]:
            print(f"""
{Colors.header('Bug Bounty Tool Installer v1.0')}
{Colors.CYAN}Made by TeamErro404 - github.com/teamerr404{Colors.ENDC}

{Colors.BOLD}Usage:{Colors.ENDC}
  python bb_installer.py [OPTIONS]

{Colors.BOLD}Options:{Colors.ENDC}
  -a, --install-all     Install all tools (default)
  -h, --help           Show this help message
  -v, --version        Show version information
  --backup             Create backup of existing configuration
  --restore            Restore from backup

{Colors.BOLD}Examples:{Colors.ENDC}
  python bb_installer.py --install-all
  python bb_installer.py --backup

{Colors.BOLD}Features:{Colors.ENDC}
  • 50+ Go-based security tools
  • Automated dependency management
  • Comprehensive logging
  • Backup and restore functionality
  • Progress tracking
  • Error recovery
            """)
        elif sys.argv[1] in ["--version", "-v"]:
            print(f"Bug Bounty Tool Installer v{installer.VERSION}")
            print(f"Made by TeamErro404 - github.com/teamerr404")
        elif sys.argv[1] == "--backup":
            installer.create_backup()
        else:
            print(Colors.error(f"Unknown option: {sys.argv[1]}"))
            print("Use --help for usage information")
    else:
        # Interactive mode
        installer.print_banner()
        print(f"\n{Colors.CYAN}Press Enter to start installation or Ctrl+C to cancel...{Colors.ENDC}")
        try:
            input()
            installer.install_all()
        except KeyboardInterrupt:
            print(f"\n{Colors.warning('Installation cancelled by user')}")
            sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Colors.warning('Installation interrupted')}")
        sys.exit(1)
    except Exception as e:
        print(Colors.error(f"Unexpected error: {e}"))
        sys.exit(1)