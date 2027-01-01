"""Print one named account's salted hash; never commit actual account configuration."""
import getpass, json, ops
if __name__=='__main__':
    name=input('Username: ').strip();role=input('Role (analyst/manager/auditor/admin): ').strip()
    if role not in ('analyst','manager','auditor','admin'):raise SystemExit('Invalid role')
    password=getpass.getpass('Password (minimum 12 characters): ')
    if len(password)<12 or password!=getpass.getpass('Confirm password: '):raise SystemExit('Password mismatch or too short')
    print(json.dumps({name:{'role':role,'password_hash':ops.hash_password(password)}}))
