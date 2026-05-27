#!/usr/bin/env python3
"""
KIRO Runner for Trading App Kite v4 Integration Testing
Orchestrates test execution, monitoring, and reporting
"""

import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path

def main():
    """Main KIRO test runner"""
    
    print("\n" + "╔" + "═"*68 + "╗")
    print("║" + " TRADING APP KITE V4 — INTEGRATION TESTING ".center(68) + "║")
    print("║" + f" {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ".center(68) + "║")
    print("║" + " Running 13 Critical Tests (Skip UI) ".center(68) + "║")
    print("╚" + "═"*68 + "╝\n")
    
    # Import test module
    try:
        from kiro_tests import run_all_tests
    except ImportError as e:
        print(f"❌ Error importing kiro_tests: {e}")
        print("Make sure kiro_tests.py is in the same directory")
        sys.exit(1)
    
    # Create results directory
    results_dir = Path("kiro_results")
    results_dir.mkdir(exist_ok=True)
    
    # Run all tests
    try:
        summary = run_all_tests()
    except Exception as e:
        print(f"\n❌ Test execution failed: {e}")
        sys.exit(1)
    
    # Save results
    results_file = results_dir / f"integration_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    
    with open(results_file, 'w') as f:
        json.dump(summary, f, indent=2)
    
    print(f"\n✅ Results saved to: {results_file}")
    
    # Generate text report
    report_file = results_dir / f"integration_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    
    with open(report_file, 'w') as f:
        f.write("="*70 + "\n")
        f.write("TRADING APP KITE V4 — INTEGRATION TEST REPORT\n")
        f.write("="*70 + "\n")
        f.write(f"Date: {summary['timestamp']}\n")
        f.write(f"Total Tests: {summary['total_tests']}\n")
        f.write(f"Passed: {summary['passed']} ✅\n")
        f.write(f"Failed: {summary['failed']} ❌\n")
        f.write(f"Skipped: {summary['skipped']} ⏭️\n")
        f.write(f"Pass Rate: {summary['pass_rate']:.1f}%\n")
        f.write(f"Total Time: {summary['total_time_seconds']/60:.1f} minutes\n")
        f.write("="*70 + "\n\n")
        
        for result in summary['results']:
            test_id = result['test_id']
            status = result['status']
            elapsed = result.get('elapsed_seconds', 0)
            
            f.write(f"{test_id}: {status} ({elapsed:.1f}s)\n")
            
            if status == 'FAIL':
                f.write(f"  Error: {result.get('error', 'Unknown')}\n")
            elif status == 'SKIP':
                f.write(f"  Reason: {result.get('reason', 'Unknown')}\n")
            
            f.write("\n")
        
        f.write("="*70 + "\n")
        
        if summary['failed'] == 0:
            f.write("✅ ALL TESTS PASSED\n")
            f.write("Status: READY FOR LIVE TRADING TOMORROW\n")
        else:
            f.write(f"⚠️  {summary['failed']} TEST(S) FAILED\n")
            f.write("Status: NEEDS FIXES BEFORE LIVE TRADING\n")
    
    print(f"✅ Report saved to: {report_file}")
    
    # Exit code based on results
    if summary['failed'] == 0:
        print("\n✅ INTEGRATION TESTING COMPLETE - ALL TESTS PASSED")
        print("Ready for live trading tomorrow at 09:15 AM\n")
        return 0
    else:
        print(f"\n⚠️  INTEGRATION TESTING COMPLETE - {summary['failed']} TEST(S) FAILED")
        print("Review errors above and fix before going live\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
