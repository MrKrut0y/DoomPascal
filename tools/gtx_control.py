"""Local Steam reference only. Not included in the RX 5000 archive."""
import sys
import multiprocessing
import pascal

if __name__=='__main__':
    multiprocessing.freeze_support()
    actions={'--check':'check','--run':'play','--restore':'restore'}
    if len(sys.argv)!=2 or sys.argv[1] not in actions:
        raise SystemExit('GTX 1080 Ti control: use --check, --run or --restore')
    print('GTX 1080 Ti | RT Off | FP32 | Lab 8 reference',flush=True)
    result=pascal.run(actions[sys.argv[1]],mode='steam',off=True,no_intro=True,control=True)
    print(result,flush=True)
